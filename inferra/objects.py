"""The one object format, for what a model found and what a person annotated alike.

An object is {"x", "y", "cls"} with an optional "score", "box" [x0, y0, x1, y1] and "outline" [[x, y], ...], all in
full-resolution picture pixels from the picture's top-left corner. The centre (x, y) is what matching and scores
use; the box and the outline are drawn, and pairing by overlap compares them (inferra.overlap). A set's shape says
what its objects carry as a whole.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping

from inferra.annotation_formats.common import DEFAULT_CLASS, MAX_CLASS, with_shapes

POINTS, BOXES, OUTLINES, MIXED = "points", "boxes", "outlines", "mixed"  # the shapes a project file names
_SHAPES = (POINTS, BOXES, OUTLINES, MIXED)


def _score(value: object) -> float | None:
    """A score that is a finite number, or None; text, true and false are not scores."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        score = float(value)
    except OverflowError:
        return None
    return score if math.isfinite(score) else None


def clean_object(raw: Mapping, default_cls: str = DEFAULT_CLASS) -> tuple[dict | None, int]:
    """One object read from a file or a model, and how many of its boxes and outlines could not be read.

    The centre and the class are read as marks always were: x and y are anything float() reads (numbers written
    as text included) that is finite, and the class is cut to MAX_CLASS characters, default_cls when there is
    none. Without such a centre the object is None and nothing is counted. A score is kept when it is a finite
    number, and otherwise left out without counting. A malformed box or outline is left out and counted, so the
    object stays as a point (see with_shapes). The input is not changed.
    """
    if not isinstance(raw, Mapping):
        return None, 0
    try:
        x, y = float(raw["x"]), float(raw["y"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return None, 0
    if not (math.isfinite(x) and math.isfinite(y)):
        return None, 0
    score = _score(raw.get("score"))
    point = {"x": x, "y": y, "cls": str(raw.get("cls", default_cls))[:MAX_CLASS],
             **({"score": score} if score is not None else {})}
    return with_shapes(point, raw.get("box"), raw.get("outline"))


def _shape(item: Mapping) -> str:
    """What one object carries: an outline counts as an outline even beside a box."""
    if item.get("outline"):
        return OUTLINES
    return BOXES if item.get("box") else POINTS


def shape_of(objects: Iterable[Mapping]) -> str:
    """What a set's objects carry: points, boxes or outlines when they all agree, else mixed; points when empty."""
    found = {_shape(item) for item in objects}
    if not found:
        return POINTS
    return found.pop() if len(found) == 1 else MIXED


def merge_shapes(a: str, b: str) -> str:
    """The shape of a set holding objects of both shapes; a name that is not a shape is passed over."""
    known = [shape for shape in (a, b) if shape in _SHAPES]
    if not known:
        return POINTS
    return known[0] if all(shape == known[0] for shape in known) else MIXED
