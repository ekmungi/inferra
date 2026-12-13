"""How far a model's landmarks lie from the reference's, across many pictures.

Nothing here reads a file: the callers give each picture's places. A point is compared when the reference and the
model both give it a place, and its distance is the straight line between them in picture pixels. A point that the
reference marks and the model gives no place is counted as not found, beside the distances and never hidden in them.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from statistics import fmean


def distances(reference: Mapping, answer: Mapping, points: Sequence[str]) -> dict[str, float | None]:
    """The distance of each of the points the reference gives a place; None for one the model gives none."""
    return {name: math.dist(reference[name], answer[name]) if name in answer else None for name in points if name in reference}


def _share(found: Sequence[float], marked: int, within: float | None) -> float | None:
    """The share of the marked points that the model placed within that distance; a point not found is not."""
    return sum(d <= within for d in found) / marked if within is not None and marked else None


def _summary(off: Sequence[float | None], within: float | None) -> dict:
    """{"marked", "compared", "missed", "mean", "largest", "share"} of the distances of some points."""
    found = [d for d in off if d is not None]
    return {"marked": len(off), "compared": len(found), "missed": len(off) - len(found), "mean": fmean(found) if found else None,
            "largest": max(found, default=None), "share": _share(found, len(off), within)}


def _rank(row: Mapping) -> tuple:
    """The largest mean distance first, then those with points not found, then those not compared; then by name."""
    return row["mean"] is None, -(row["mean"] or 0.0), -row["missed"], row["name"]


def table(pictures: Sequence[Mapping], points: Sequence[str], within: float | None) -> dict:
    """One output's landmarks across many pictures.

    pictures holds one {"media", "name", "reference", "answer"} each, where reference and answer are {point: [x, y]}
    or None; points are the points' names in order, and within the distance in pixels that counts as right, or None.
    Returns the summary over every point of every picture that has an answer, with "within" and how many pictures there
    are, have a reference, have an answer and have both; "by_point", each point's summary; and "rows", the pictures
    with both, each with its summary and its "worst" point, the largest mean distance first.
    """
    rows, every = [], {name: [] for name in points}
    for picture in pictures:
        if picture["reference"] is None or picture["answer"] is None:
            continue
        off = distances(picture["reference"], picture["answer"], points)
        for name, distance in off.items():
            every[name].append(distance)
        found = {name: distance for name, distance in off.items() if distance is not None}
        rows.append({"media": picture["media"], "name": picture["name"], **_summary(list(off.values()), within),
                     "worst": max(found, key=found.get) if found else None})
    return {**_summary([d for off in every.values() for d in off], within), "within": within, "pictures": len(pictures),
            "with_reference": sum(p["reference"] is not None for p in pictures),
            "with_answer": sum(p["answer"] is not None for p in pictures), "with_both": len(rows),
            "by_point": [{"name": name, **_summary(off, within)} for name, off in every.items()],
            "rows": sorted(rows, key=_rank)}
