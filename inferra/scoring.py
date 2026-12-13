"""Marks made by people, and how a model's objects compare with them.

A picture's marks are in a project's annotation set (inferra.annotation_sets), one "<picture stem>.marks.json"
per picture, which names the picture it belongs to:

    {"picture": "images/spots.png", "note": "Marked by A. on 3 May.", "distance": 10,
     "marks": [{"x": 120.5, "y": 88.0, "cls": "spot"}, ...]}

x and y are in picture pixels. A mark may also hold a "box" and an "outline" (inferra.objects), which are
drawn and never change how it pairs by distance. An object pairs with a mark when its centre lies within distance pixels
of it, one object to one mark, closest pairs first; when the model knows every class the marks use, an object
pairs only with a mark of its own class. A picture may be annotated in several sets, and a run is compared with
each of them (scored).
"""

from __future__ import annotations

import logging
import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path

from inferra.areas import clean_areas
from inferra.json_files import positive_number, read_json
from inferra.label_scores import verdict
from inferra.labels import clean_labels
from inferra.landmarks import clean_landmarks
from inferra.objects import clean_object
from inferra.overlap import TooMany, score_overlap
from inferra.picture_numbers import clean_numbers

log = logging.getLogger(__name__)

MARKS_SUFFIX = ".marks.json"
DEFAULT_DISTANCE = 10.0  # pixels
MAX_MARKS = 200_000
ALL = "all"  # the row that ignores class


def read_marks_counted(path: Path) -> tuple[dict | None, int]:
    """A marks file as {"note", "distance", "marks", "labels", "areas", "numbers", "heat", "landmarks"}, and how
    many boxes and outlines in it could not be read. A label, a number, a landmark, or an entry of areas or heat that cannot be read is left out
    and logged, and is not part of that count. areas and heat name the picture's map files by output name
    (inferra.areas, inferra.heat_maps).

    (None, 0) when the file cannot be read. An entry without a finite centre is dropped; an entry whose box or
    outline is malformed keeps its centre and class without it (inferra.objects.clean_object). At most MAX_MARKS
    entries are read. labels, numbers and landmarks hold the picture's own by output name (inferra.labels,
    inferra.picture_numbers and inferra.landmarks), {} when the file has none.
    """
    try:
        raw = read_json(path)
    except (OSError, ValueError) as error:
        log.warning("ignoring the marks in %s: %s", path, error)
        return None, 0
    if not isinstance(raw, dict) or not isinstance(raw.get("marks"), list):
        log.warning("ignoring the marks in %s: it needs a list called marks", path)
        return None, 0
    marks, unread = [], 0
    for entry in raw["marks"][:MAX_MARKS]:
        item, dropped = clean_object(entry)
        if item is not None:
            marks.append(item)
            unread += dropped
    distance = positive_number(raw.get("distance")) or DEFAULT_DISTANCE
    labels, unread_labels = clean_labels(raw.get("labels"))
    areas, unread_areas = clean_areas(raw.get("areas"))
    numbers, unread_numbers = clean_numbers(raw.get("numbers"))
    heat, unread_heat = clean_areas(raw.get("heat"))  # a heat map's file is named as an areas file is
    landmarks, unread_landmarks = clean_landmarks(raw.get("landmarks"))
    if unread_labels or unread_areas or unread_numbers or unread_heat or unread_landmarks:
        log.warning("%s: %d of its labels, %d of its areas, %d of its numbers, %d of its heat maps and %d of its landmarks "
                    "could not be read and are left out", path, unread_labels, unread_areas, unread_numbers, unread_heat,
                    unread_landmarks)
    return {"note": str(raw.get("note", ""))[:400], "distance": distance, "marks": marks, "labels": labels,
            "areas": areas, "numbers": numbers, "heat": heat, "landmarks": landmarks}, unread


def read_marks(path: Path) -> dict | None:
    """A marks file as read_marks_counted gives it, or None when it cannot be read; bad entries and shapes are dropped
    (read_marks_counted counts them)."""
    return read_marks_counted(path)[0]


def inside(item: dict, region: list | tuple) -> bool:
    """Whether a point lies in the region [x, y, w, h]."""
    x, y, w, h = region
    return x <= item["x"] < x + w and y <= item["y"] < y + h


def pair(marks: list[dict], objects: list[dict], distance: float, by_class: bool) -> tuple[list[bool], list[bool]]:
    """Pair objects with marks one to one, closest first. Returns (mark paired?, object paired?) per item."""
    cell = max(distance, 1e-6)
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    for i, mark in enumerate(marks):
        grid[(math.floor(mark["x"] / cell), math.floor(mark["y"] / cell))].append(i)
    candidates = []
    for j, item in enumerate(objects):
        gx, gy = math.floor(item["x"] / cell), math.floor(item["y"] / cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for i in grid.get((gx + dx, gy + dy), ()):
                    if by_class and marks[i]["cls"] != item["cls"]:
                        continue
                    d = math.hypot(marks[i]["x"] - item["x"], marks[i]["y"] - item["y"])
                    if d <= distance:
                        candidates.append((d, i, j))
    marked, found = [False] * len(marks), [False] * len(objects)
    for _, i, j in sorted(candidates):
        if not marked[i] and not found[j]:
            marked[i] = found[j] = True
    return marked, found


def _row(name: str, marked: int, found: int, paired: int) -> dict:
    precision = paired / found if found else None
    recall = paired / marked if marked else None
    f1 = 2 * paired / (marked + found) if marked + found else None
    return {"name": name, "marked": marked, "found": found, "paired": paired,
            "precision": precision, "recall": recall, "f1": f1}


def score(marks: list[dict], objects: list[dict], model_classes, distance: float) -> dict:
    """Compare a model's objects with the marks in the same region.

    Returns {"rows", "by_class", "distance", "mark_paired", "object_paired"}: one row per class when
    pairing goes by class, and always a row for all classes together.
    """
    by_class = bool(marks) and {m["cls"] for m in marks} <= set(model_classes)
    mark_ok, object_ok = pair(marks, objects, distance, by_class)
    rows = []
    if by_class:
        names = list(dict.fromkeys([*model_classes, *(m["cls"] for m in marks)]))
        for name in names:
            rows.append(_row(name, sum(m["cls"] == name for m in marks), sum(o["cls"] == name for o in objects),
                             sum(ok for m, ok in zip(marks, mark_ok) if m["cls"] == name)))
    rows.append(_row(ALL, len(marks), len(objects), sum(mark_ok)))
    return {"rows": rows, "by_class": by_class, "distance": distance, "mark_paired": mark_ok, "object_paired": object_ok}


def _set_score(document: Mapping, objects: list[dict], region: list | tuple | None, model_classes) -> dict:
    """One set's comparison with a run: its rows, and its marks inside the region named by their indexes. A
    region of None is the whole picture, with every mark. Under "overlap" is the same comparison by how much the
    shapes overlap (inferra.overlap), None when none was made; "no_overlap" then says why: "shapes" when a mark
    or an object here has no shape, "many" when there are too many shapes, or too many lying on each other, to
    compare in a few seconds."""
    marks = document["marks"]
    in_region = [i for i, mark in enumerate(marks) if region is None or inside(mark, region)]
    here = [marks[i] for i in in_region]
    compared = score(here, objects, model_classes, document["distance"])
    try:
        shaped = score_overlap(here, objects, model_classes)
        why = "" if shaped else "shapes"
    except TooMany:
        shaped, why = None, "many"
    overlap = shaped and {"rows": shaped["rows"], "by_class": shaped["by_class"], "share": shaped["share"],
                          "mark_paired": shaped["mark_paired"], "paired": shaped["object_paired"]}
    return {"rows": compared["rows"], "by_class": compared["by_class"], "distance": compared["distance"],
            "in_region": in_region, "mark_paired": compared["mark_paired"], "paired": compared["object_paired"],
            "overlap": overlap, "no_overlap": why}


def _label_verdicts(result: Mapping, document: Mapping) -> dict:
    """For each label of a run, the set's reference class and whether the run's class is it: {name: {"reference",
    "correct"}}, both None without a reference label. A run on a part of the picture gets no verdicts, because
    the reference label describes the whole picture."""
    if not result.get("whole"):
        return {}
    reference = document.get("labels", {})
    return {name: {"reference": reference[name]["cls"] if name in reference else None,
                   "correct": verdict(reference.get(name), label)} for name, label in result["labels"].items()}


def scored(result: dict, documents: Sequence[Mapping], model_classes) -> dict:
    """A run's result with "scores": its comparison with every annotation set of the picture, by set id.

    documents are the picture's sets as inferra.library.Library.annotations gives them. Each set's comparison is
    {"rows", "by_class", "distance", "in_region", "mark_paired", "paired", "overlap", "no_overlap"}: in_region holds the indexes, into that
    set's marks, of the marks inside the run's region, mark_paired whether each of those paired, and paired whether
    each of the run's objects did. Indexes rather than copies, so the marks' outlines are not sent a second time.
    A result with "labels" also gets, for each set, "labels": the verdict on each label (_label_verdicts).
    The result is not changed.
    """
    scores = {document["id"]: _set_score(document, result["objects"], result["region"], model_classes)
              for document in documents}
    if "labels" in result:
        scores = {document["id"]: {**scores[document["id"]], "labels": _label_verdicts(result, document)}
                  for document in documents}
    return {**result, "scores": scores}
