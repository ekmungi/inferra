"""What the annotation readers share: the error they raise, what one entry holds, the box and outline an object
may carry, and reading text safely."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from inferra.outlines import clean_box, clean_outline

DEFAULT_CLASS = "object"  # the class read_marks gives a mark that names none
MAX_CLASS = 80  # characters; read_marks cuts longer names
HOLD_MARGIN = 1.0  # pixels a centre may lie outside its box, for coordinates rounded at the box's edge


class AnnotationError(ValueError):
    """An annotation file that cannot be imported; the message names the file and says why."""


@dataclass(frozen=True)
class Entry:
    """The marks one annotation entry holds for one picture."""

    picture: str  # the name the entry gives its picture, as written
    marks: tuple[dict, ...]
    source: Path
    note: str = ""  # empty: the importer writes its own
    distance: float | None = None  # None: the caller's distance applies
    size: tuple[int, int] | None = None  # the (width, height) the annotation says its picture has
    strict_size: bool = False  # True when another size than the picture's means the entry is wrong


@dataclass(frozen=True)
class Reading:
    """What one annotation file holds."""

    entries: tuple[Entry, ...]
    warnings: tuple[str, ...] = ()


def mark(x: object, y: object, cls: str) -> dict | None:
    """A mark at (x, y), or None when x or y is not a finite number."""
    try:
        at_x, at_y = float(x), float(y)
    except (TypeError, ValueError, OverflowError):
        return None
    if not (math.isfinite(at_x) and math.isfinite(at_y)):
        return None
    return {"x": at_x, "y": at_y, "cls": cls[:MAX_CLASS]}


def _absent(value: object) -> bool:
    """Whether a shape field says there is no shape: missing, null or an empty list."""
    return value is None or (isinstance(value, (list, tuple)) and not value)


def _holds(box: list[float], x: float, y: float) -> bool:
    """Whether a box holds a centre, give or take HOLD_MARGIN."""
    return box[0] - HOLD_MARGIN <= x <= box[2] + HOLD_MARGIN and box[1] - HOLD_MARGIN <= y <= box[3] + HOLD_MARGIN


def with_shapes(point: dict, box: object = None, outline: object = None) -> tuple[dict, int]:
    """The point as a new object with its box and outline when they can be read, and how many could not be.

    A box must hold the point's centre, give or take HOLD_MARGIN, so that a box written as corner, width and height
    is not taken for two corners. An outline need not: an object in several pieces keeps the outline of its
    largest piece. Missing, null and empty shapes are no shape and are not counted. The point is not changed.
    """
    shapes, dropped = {}, 0
    if not _absent(box):
        cleaned = clean_box(box)
        if cleaned is not None and _holds(cleaned, point["x"], point["y"]):
            shapes["box"] = cleaned
        else:
            dropped += 1
    if not _absent(outline):
        cleaned = clean_outline(outline)
        if cleaned is not None:
            shapes["outline"] = cleaned
        else:
            dropped += 1
    return {**point, **shapes}, dropped


def unread_shapes(name: str, number: int) -> str:
    """The warning for a file's boxes and outlines that could not be read, whose objects stay as points."""
    if number == 1:
        return f"{name}: 1 box or outline could not be read, so its object is kept without it"
    return f"{name}: {number} boxes or outlines could not be read, so their objects are kept without them"


def class_name(value: object) -> str | None:
    """A class name from a file's value; None when it names nothing."""
    if value is None or isinstance(value, (dict, list)):
        return None
    return str(value).strip() or None


def counted(number: int, noun: str) -> str:
    """"1 object" or "3 objects"."""
    if number == 1:
        return f"1 {noun}"
    return f"{number} {noun[:-1]}ies" if noun.endswith("y") else f"{number} {noun}s"


def load_text(path: Path) -> str:
    """A text file's content, with or without the byte-order mark Excel writes."""
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise AnnotationError(f"{path.name}: not UTF-8 text; save it as UTF-8 and import it again") from None
    except OSError as error:
        raise AnnotationError(f"{path.name}: cannot be read: {error.strerror or error}") from None


def load_json(path: Path) -> object:
    """A JSON file's content."""
    text = load_text(path)
    try:
        return json.loads(text)
    except (ValueError, RecursionError) as error:
        raise AnnotationError(f"{path.name}: not readable JSON: {error}") from None
