"""Marks made by people, and how a model's objects compare with them.

A picture's marks are in a project's annotation set (inferra.annotation_sets), one "<picture stem>.marks.json"
per picture, which names the picture it belongs to:

    {"picture": "images/spots.png", "note": "Marked by A. on 3 May.", "distance": 10,
     "marks": [{"x": 120.5, "y": 88.0, "cls": "spot"}, ...]}

x and y are in picture pixels. A mark may also hold a "box" and an "outline" (inferra.objects), which are
drawn and never change how it pairs. An object pairs with a mark when its centre lies within distance pixels
of it, one object to one mark, closest pairs first; when the model knows every class the marks use, an object
pairs only with a mark of its own class. A picture may be annotated in several sets, and a run is compared with
each of them (scored).
"""

from __future__ import annotations

import json
import logging
import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path

from inferra.objects import clean_object

log = logging.getLogger(__name__)

MARKS_SUFFIX = ".marks.json"
DEFAULT_DISTANCE = 10.0  # pixels
MAX_MARKS = 200_000
ALL = "all"  # the row that ignores class
SHAPE_FIELDS = ("box", "outline")  # only drawn, so the fields the page read before it knew of sets leave them out


def read_marks_counted(path: Path) -> tuple[dict | None, int]:
    """A marks file as {"note", "distance", "marks"}, and how many boxes and outlines in it could not be read.

    (None, 0) when the file cannot be read. An entry without a finite centre is dropped; an entry whose box or
    outline is malformed keeps its centre and class without it (inferra.objects.clean_object). At most MAX_MARKS
    entries are read.
    """
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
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
    distance = raw.get("distance", DEFAULT_DISTANCE)
    distance = float(distance) if isinstance(distance, (int, float)) and distance > 0 else DEFAULT_DISTANCE
    return {"note": str(raw.get("note", ""))[:400], "distance": distance, "marks": marks}, unread


def read_marks(path: Path) -> dict | None:
    """A marks file as {"note", "distance", "marks"}, or None when it cannot be read; bad entries and shapes are
    dropped (read_marks_counted counts the shapes)."""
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


def _set_score(document: Mapping, objects: list[dict], region: list | tuple, model_classes) -> dict:
    """One set's comparison with a run: its rows, and its marks inside the region named by their indexes."""
    marks = document["marks"]
    in_region = [i for i, mark in enumerate(marks) if inside(mark, region)]
    compared = score([marks[i] for i in in_region], objects, model_classes, document["distance"])
    return {"rows": compared["rows"], "by_class": compared["by_class"], "distance": compared["distance"],
            "in_region": in_region, "mark_paired": compared["mark_paired"], "paired": compared["object_paired"]}


def scored(result: dict, documents: Sequence[Mapping], model_classes) -> dict:
    """A run's result with "scores": its comparison with every annotation set of the picture, by set id.

    documents are the picture's sets as inferra.library.Library.annotations gives them. Each set's comparison is
    {"rows", "by_class", "distance", "in_region", "mark_paired", "paired"}: in_region holds the indexes, into that
    set's marks, of the marks inside the run's region, mark_paired whether each of those paired, and paired whether
    each of the run's objects did. Indexes rather than copies, so the marks' outlines are not sent a second time.
    The result is not changed.
    """
    scores = {document["id"]: _set_score(document, result["objects"], result["region"], model_classes)
              for document in documents}
    return {**result, "scores": scores}


def as_points(marks: Sequence[Mapping]) -> list[dict]:
    """Marks without their boxes and outlines."""
    return [{key: value for key, value in mark.items() if key not in SHAPE_FIELDS} for mark in marks]


def with_old_score(result: dict, documents: Sequence[Mapping]) -> dict:
    """A scored result with the fields the page read before it knew of sets, for the first set: "score" with its
    rows and its marks inside the region as points with "paired", and "paired" on each object. Unchanged when the
    picture has no set."""
    if not documents:
        return result
    first, marks = result["scores"][documents[0]["id"]], documents[0]["marks"]
    in_region = as_points([marks[i] for i in first["in_region"]])
    old = {"rows": first["rows"], "by_class": first["by_class"], "distance": first["distance"],
           "marks": [{**mark, "paired": ok} for mark, ok in zip(in_region, first["mark_paired"])]}
    objects = [{**item, "paired": ok} for item, ok in zip(result["objects"], first["paired"])]
    return {**result, "objects": objects, "score": old}
