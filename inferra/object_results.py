"""Found objects against a human set across the pictures of a project: the sums, each picture's mistakes, the intervals.

The open picture shows what a model missed and found wrongly there. The strip of pictures and the results screen need
the same for every picture, for each set of stored answers. Each picture is scored by the functions that score the open
one (inferra.scoring.score, inferra.overlap.score_overlap), so a sum is always the sum of what the pictures show.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import numpy as np
from fastapi import APIRouter, HTTPException

from inferra.annotation_sets import SetIndex, read_document
from inferra.label_results import SetId, answers_json, is_answers
from inferra.label_scores import verdict
from inferra.overlap import TooMany, score_overlap
from inferra.scoring import ALL, score

DRAWS = 1000  # samples of the pictures behind an interval: enough for a steady second decimal, in milliseconds
SEED = 7  # fixed, so that the same answers always give the same interval
TAILS = (2.5, 97.5)  # the percentiles that leave 95% between them
Z_95 = 1.959964  # the normal distribution's width for 95%
RATES = ("precision", "recall", "f1")
Counts = tuple[int, int, int]  # marked, found and paired objects


def rates(marked: int, found: int, paired: int) -> dict:
    """Precision, recall and F1 score of counted objects; a rate without anything to divide by is None."""
    return {"precision": paired / found if found else None, "recall": paired / marked if marked else None,
            "f1": 2 * paired / (marked + found) if marked + found else None}


def rate_intervals(counts: Sequence[Counts]) -> dict:
    """The 95% interval of each rate as [low, high], from DRAWS samples of the pictures, drawn with replacement. None
    for fewer than two pictures, and for a rate that has nothing to divide by in some sample."""
    if len(counts) < 2:
        return dict.fromkeys(RATES)
    drawn = np.random.default_rng(SEED).integers(0, len(counts), size=(DRAWS, len(counts)))
    marked, found, paired = np.asarray(counts, dtype=float)[drawn].sum(axis=1).T
    parts = {"precision": (paired, found), "recall": (paired, marked), "f1": (2 * paired, marked + found)}
    return {name: [float(edge) for edge in np.percentile(above / below, TAILS)] if below.all() else None
            for name, (above, below) in parts.items()}


def count_interval(right: int, total: int) -> list[float] | None:
    """The 95% interval of a share of pictures by Wilson's formula, as [low, high]; None without pictures."""
    if not total:
        return None
    share, square = right / total, Z_95 ** 2
    middle = (share + square / (2 * total)) / (1 + square / total)
    wide = Z_95 * math.sqrt(share * (1 - share) / total + square / (4 * total ** 2)) / (1 + square / total)
    return [middle - wide, middle + wide]


def _compared(truth: Mapping, answer: Mapping, classes: Sequence[str], by_overlap: bool) -> tuple[list[dict], bool]:
    """One picture's rows, and whether it was paired by distance although overlap was asked for, as a pane does when
    a shape is missing or there are too many."""
    if by_overlap:
        try:
            shaped = score_overlap(truth["marks"], answer["marks"], classes)
        except TooMany:
            shaped = None
        if shaped:
            return shaped["rows"], False
    rows = score(truth["marks"], answer["marks"], classes, truth["distance"])["rows"]
    return rows, by_overlap and bool(truth["marks"] or answer["marks"])


def _wrong_labels(truth: Mapping, answer: Mapping) -> int:
    """How many of a picture's stored labels differ from the reference; a label without a reference is not counted."""
    return sum(verdict(truth["labels"].get(name), label) is False for name, label in answer["labels"].items())


def _summed(pictures: Sequence[tuple[dict, list[dict]]]) -> tuple[dict | None, list[dict]]:
    """The row of all objects with its intervals, None without any object, and one row per class where classes count."""
    sums: dict[str, Counts] = {}
    for _, rows in pictures:
        for row in rows:
            before = sums.get(row["name"], (0, 0, 0))
            sums[row["name"]] = tuple(a + row[key] for a, key in zip(before, ("marked", "found", "paired"), strict=True))
    marked, found, paired = sums.pop(ALL, (0, 0, 0))
    if not marked + found:
        return None, []
    intervals = rate_intervals([(p["marked"], p["found"], p["paired"]) for p, _ in pictures])
    total = {"marked": marked, "found": found, "paired": paired, **rates(marked, found, paired), "intervals": intervals}
    return total, [{"name": name, "marked": c[0], "found": c[1], "paired": c[2], **rates(*c)} for name, c in sums.items()]


def answers_scores(media: Sequence, truths: Mapping[str, Mapping], index: SetIndex, by_overlap: bool) -> dict:
    """One set of stored answers against the human set's documents, by the picture's name: what answers_json gives, and
    {"pictures", "total", "by_class", "exact", "exact_interval", "by_distance", "missing"}. missing counts the pictures
    that have a reference and no stored answer, which no number covers."""
    scored, by_distance, missing = [], 0, 0
    for item in media:
        truth = truths.get(item.name)
        if truth is None:
            continue
        path = index.file_for(item.name)
        answer = read_document(path) if path is not None else None
        if answer is None:
            missing += 1
            continue
        rows, fell_back = _compared(truth, answer, index.entry.classes, by_overlap)
        by_distance += fell_back
        whole = rows[-1]  # the row of all objects comes last
        picture = {"media": item.id, "name": item.name, "marked": whole["marked"], "found": whole["found"],
                   "paired": whole["paired"], "wrong_labels": _wrong_labels(truth, answer)}
        scored.append((picture, rows))
    pictures = [picture for picture, _ in scored]
    total, by_class = _summed(scored)
    exact = sum(p["marked"] == p["found"] for p in pictures)
    return {**answers_json(index), "pictures": pictures, "total": total, "by_class": by_class, "exact": exact,
            "exact_interval": count_interval(exact, len(pictures)), "by_distance": by_distance, "missing": missing}


def object_scores(library, project_id: str, reference_id: str | None, by_overlap: bool) -> dict:
    """Every set of stored answers of a project against one human set, the first when reference_id is None:
    {"reference", "rule", "distance": the least and the largest matching distance, "answers"}. A project without a
    human set has no answers to compare. Raises HTTPException 404 for an unknown project or human set."""
    listed = library.listing(project_id)
    people = [s for s in listed.sets if not is_answers(s)]
    reference = next((s for s in people if reference_id is None or s.id == reference_id), None)
    rule = "overlap" if by_overlap else "distance"
    if reference is None:
        if reference_id is not None:
            raise HTTPException(404, "There is no such annotation set in this project.")
        return {"reference": None, "rule": rule, "distance": None, "answers": []}
    media = [item for item in listed.media if item.kind != "video"]
    paths = ((item.name, reference.file_for(item.name)) for item in media)
    read = {name: read_document(path) for name, path in paths if path is not None}
    truths = {name: document for name, document in read.items() if document is not None}
    distances = [document["distance"] for document in truths.values()]
    return {"reference": {"id": reference.id, "label": reference.entry.label}, "rule": rule,
            "distance": [min(distances), max(distances)] if distances else None,
            "answers": [answers_scores(media, truths, s, by_overlap) for s in listed.sets if is_answers(s)]}


def object_routes(library) -> APIRouter:
    """The request that gives the page every stored model's objects across a project's pictures."""
    router = APIRouter()

    @router.get("/api/projects/{project_id}/object-scores")
    def scores(project_id: str, reference: SetId | None = None, overlap: bool = False) -> dict:
        """The sums, the mistakes of each picture and the intervals of every set of stored answers of a project."""
        return object_scores(library, project_id, reference, overlap)

    return router
