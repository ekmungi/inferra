"""How much two objects' shapes overlap, and a model's objects paired with marks by that overlap.

An object's shape is its outline, or else its box (inferra.objects). Two shapes overlap by their intersection over
their union, from 0 to 1. Two boxes are compared exactly; an outline is filled into a grid of GRID by GRID cells
stretched over the rectangle around the two shapes, each direction on its own, so a small shape is drawn as
finely as a large one and a long thin one as finely across as along. The share is then right to about 0.02, and
two outlines that only touch along an edge share about 0.01, not 0, because the cells on the edge count for both. A found object pairs with a mark when the two overlap by at least SHARE, one object to one mark, the
largest overlaps first; pairing goes by class under the rule that pairing by distance uses (inferra.scoring).

The work is bounded, because a marks file may hold 200,000 marks and every pair of touching shapes costs a
filling: a pair whose rectangles share too little to reach SHARE is dropped before anything is filled, and above
SHAPES_MAX shapes, TOUCHING_MAX touching pairs or FILLED_MAX pairs to fill, no comparison is made (TooMany).

Beside precision, recall and F1, a class gets the mean overlap of its pairs and its panoptic quality: the sum of
the pairs' overlaps divided by the pairs plus half of the marks and half of the objects left unpaired.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence

import cv2
import numpy as np

SHARE = 0.5  # the overlap from which an object and a mark pair, the usual limit for outlined objects
GRID = 128  # cells along each side of the grid two outlines are filled into
CELLS_MAX = 64  # grid cells one shape may be listed in while candidates are sought; a larger shape meets every other
SHAPES_MAX = 50_000  # marks and objects of one comparison; listing more in the grid alone takes seconds
TOUCHING_MAX = 500_000  # pairs whose rectangles touch that one comparison looks at
FILLED_MAX = 30_000  # pairs one comparison fills into the grid, a few seconds of work at most
ALL = "all"  # the row that ignores class, as in inferra.scoring

Bounds = tuple[float, float, float, float]


class TooMany(Exception):
    """The comparison by overlap would take too long: too many shapes, or too many of them lie on each other."""


def has_shape(item: Mapping) -> bool:
    """Whether an object carries an outline or a box that can be compared."""
    return bounds(item) is not None


def bounds(item: Mapping) -> Bounds | None:
    """The rectangle around an object's shape as (x0, y0, x1, y1), or None when it has none. A shape whose
    numbers are not all finite is none: a marks file never holds one, but a model may give such a box."""
    try:
        if item.get("outline"):
            xs, ys = zip(*item["outline"])
            found = (min(xs), min(ys), max(xs), max(ys))
        elif item.get("box"):
            x0, y0, x1, y1 = item["box"]
            found = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        else:
            return None
        return found if all(math.isfinite(v) for v in found) else None
    except (TypeError, ValueError):
        return None


def _corners(item: Mapping) -> list[list[float]]:
    """The points around an object's shape: its outline, or the four corners of its box."""
    if item.get("outline"):
        return item["outline"]
    x0, y0, x1, y1 = bounds(item)
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _box_iou(a: Bounds, b: Bounds) -> float:
    """The exact overlap of two rectangles."""
    width, height = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    shared = width * height
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - shared
    return shared / union if union > 0 else 0.0


def _area(item: Mapping) -> float:
    """The area inside an object's shape by its corner points, 0 without a shape. For an outline that crosses
    itself this is at most the area that is filled, so it never makes the bound below too strict."""
    if not has_shape(item):
        return 0.0
    points = np.asarray(_corners(item), dtype=float)
    x, y = points[:, 0], points[:, 1]
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2)


def _can_reach(first: Bounds, second: Bounds, larger_area: float, share: float) -> bool:
    """Whether two shapes could overlap by share at all: what they share lies inside both rectangles, and both
    together cover at least the larger of the two. A shape without area is never ruled out this way."""
    width, height = min(first[2], second[2]) - max(first[0], second[0]), min(first[3], second[3]) - max(first[1], second[1])
    return larger_area <= 0 or max(width, 0.0) * max(height, 0.0) >= share * larger_area


def _filled(item: Mapping, left: float, top: float, scale: tuple[float, float]) -> np.ndarray:
    """An object's shape filled into the grid whose corner is (left, top), scale cells to a pixel across and
    down. The two may differ: stretching one direction changes no share of an area."""
    points = np.rint((np.asarray(_corners(item), dtype=float) - (left, top)) * scale).astype(np.int32)
    mask = np.zeros((GRID + 1, GRID + 1), dtype=np.uint8)
    cv2.fillPoly(mask, [points], 1)
    return mask.astype(bool)


def iou(a: Mapping, b: Mapping) -> float:
    """How much two objects' shapes overlap, from 0 to 1; 0 when either has no shape or their rectangles do not
    meet."""
    first, second = bounds(a), bounds(b)
    if first is None or second is None:
        return 0.0
    if not a.get("outline") and not b.get("outline"):
        return _box_iou(first, second)
    if min(first[2], second[2]) < max(first[0], second[0]) or min(first[3], second[3]) < max(first[1], second[1]):
        return 0.0
    left, top = min(first[0], second[0]), min(first[1], second[1])
    width, height = max(first[2], second[2]) - left, max(first[3], second[3]) - top
    if width <= 0 or height <= 0:  # both shapes lie on one line and enclose nothing
        return 0.0
    scale = (GRID / width, GRID / height)
    one, other = _filled(a, left, top, scale), _filled(b, left, top, scale)
    union = np.count_nonzero(one | other)
    return float(np.count_nonzero(one & other) / union) if union else 0.0


def _candidates(marks: Sequence[Mapping], objects: Sequence[Mapping]) -> list[tuple[int, int]]:
    """The (mark, object) pairs whose rectangles touch, found through a grid so that not every pair is tried.
    Raises TooMany above SHAPES_MAX shapes or TOUCHING_MAX such pairs."""
    if len(marks) + len(objects) > SHAPES_MAX:
        raise TooMany()
    mark_bounds, object_bounds = [bounds(m) for m in marks], [bounds(o) for o in objects]
    sides = [max(b[2] - b[0], b[3] - b[1]) for b in (*mark_bounds, *object_bounds) if b is not None]
    cell = max(float(np.median(sides)) if sides else 1.0, 1e-6)

    def cells(b: Bounds) -> list[tuple[int, int]] | None:
        """The grid cells a rectangle covers; None for one that covers too many to list."""
        x0, y0, x1, y1 = (math.floor(v / cell) for v in b)
        if (x1 - x0 + 1) * (y1 - y0 + 1) > CELLS_MAX:
            return None
        return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]

    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    large: list[int] = []  # objects too large for the grid meet every mark
    for j, b in enumerate(object_bounds):
        if b is None:
            continue
        covered = cells(b)
        if covered is None:
            large.append(j)
        else:
            for key in covered:
                grid[key].append(j)
    pairs: list[tuple[int, int]] = []
    for i, b in enumerate(mark_bounds):
        if b is None:
            continue
        covered = cells(b)
        near = range(len(objects)) if covered is None else sorted({j for key in covered for j in grid.get(key, ())} | set(large))
        for j in near:
            o = object_bounds[j]
            if o is not None and min(b[2], o[2]) >= max(b[0], o[0]) and min(b[3], o[3]) >= max(b[1], o[1]):
                pairs.append((i, j))
        if len(pairs) > TOUCHING_MAX:
            raise TooMany()
    return pairs


def pair_by_overlap(marks: Sequence[Mapping], objects: Sequence[Mapping], share: float,
                    by_class: bool) -> tuple[list[bool], list[bool], list[float | None]]:
    """Pair objects with marks one to one, the largest overlaps first, when they overlap by at least share.

    Returns (mark paired?, object paired?, the overlap of each mark's pair or None). Equal overlaps pair in the
    order of the marks, then of the objects. Raises TooMany when the comparison would take too long.
    """
    mark_areas, object_areas = [_area(m) for m in marks], [_area(o) for o in objects]
    found, filled = [], 0
    for i, j in _candidates(marks, objects):
        if by_class and marks[i]["cls"] != objects[j]["cls"]:
            continue
        if not _can_reach(bounds(marks[i]), bounds(objects[j]), max(mark_areas[i], object_areas[j]), share):
            continue
        filled += 1
        if filled > FILLED_MAX:
            raise TooMany()
        overlap = iou(marks[i], objects[j])
        if overlap >= share:
            found.append((-overlap, i, j))
    marked, taken = [False] * len(marks), [False] * len(objects)
    overlaps: list[float | None] = [None] * len(marks)
    for negative, i, j in sorted(found):
        if not marked[i] and not taken[j]:
            marked[i] = taken[j] = True
            overlaps[i] = -negative
    return marked, taken, overlaps


def _row(name: str, marked: int, found: int, overlaps: Sequence[float]) -> dict:
    """One class's numbers by overlap; a rate without anything to divide by is None."""
    paired = len(overlaps)
    return {"name": name, "marked": marked, "found": found, "paired": paired,
            "precision": paired / found if found else None, "recall": paired / marked if marked else None,
            "f1": 2 * paired / (marked + found) if marked + found else None,
            "overlap": sum(overlaps) / paired if paired else None,
            "pq": 2 * sum(overlaps) / (marked + found) if marked + found else None}


def score_overlap(marks: Sequence[Mapping], objects: Sequence[Mapping], model_classes, share: float = SHARE) -> dict | None:
    """Compare a model's objects with the marks of the same region by how much their shapes overlap.

    Returns {"rows", "by_class", "share", "mark_paired", "object_paired"}, with one row per class when pairing
    goes by class and always a row for all classes together; each row adds "overlap", the mean overlap of its
    pairs, and "pq", its panoptic quality. None when a mark or an object has no outline and no box, because such
    a one could never pair and would count as a mistake that it is not. Raises TooMany when the comparison would
    take too long.
    """
    if not all(has_shape(item) for item in (*marks, *objects)):
        return None
    by_class = bool(marks) and {m["cls"] for m in marks} <= set(model_classes)
    mark_ok, object_ok, overlaps = pair_by_overlap(marks, objects, share, by_class)
    rows = []
    if by_class:
        for name in dict.fromkeys([*model_classes, *(m["cls"] for m in marks)]):
            rows.append(_row(name, sum(m["cls"] == name for m in marks), sum(o["cls"] == name for o in objects),
                             [v for m, v in zip(marks, overlaps) if m["cls"] == name and v is not None]))
    rows.append(_row(ALL, len(marks), len(objects), [v for v in overlaps if v is not None]))
    return {"rows": rows, "by_class": by_class, "share": share, "mark_paired": mark_ok, "object_paired": object_ok}
