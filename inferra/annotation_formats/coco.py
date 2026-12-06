"""Read a COCO JSON file: each object is placed at its box's centre, or else its outline's or its mask's, and keeps
its box, and as its outline its largest polygon or the traced outline of its run-length mask."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from inferra.annotation_formats.common import (
    DEFAULT_CLASS, AnnotationError, Entry, Reading, class_name, counted, load_json, mark, unread_shapes, with_shapes,
)
from inferra.annotation_formats.geometry import polygon_centre
from inferra.annotation_formats.rle import MAX_WINDOW, OverBudget, decode_rle
from inferra.outlines import largest_ring, made_outline, trace

PIXEL_MIDDLE = 0.5  # a pixel's middle lies half a pixel in from its top-left corner
RLE_BUDGET = 8  # one file's masks may decode at most 8 times the pixels of its largest picture, as masks.py allows
SMALLEST_PICTURE = 2048 * 2048  # pixels the budget assumes at least, so a file stating small or no sizes still reads


@dataclass(frozen=True)
class _Segmentation:
    """What an object's segmentation gives: a centre and an outline when they can be read, and whether a
    segmentation was written but could not be read, as a run-length mask or as polygons."""

    centre: tuple[float, float] | None = None
    outline: list[list[float]] | None = None
    unread_mask: bool = False
    unread_outline: bool = False
    decoded: int = 0  # the pixels decoding a run-length mask cost
    over_budget: bool = False  # a run-length mask left undecoded because the file's budget was spent


def looks_like(data: object) -> bool:
    """Whether JSON content is a COCO file's."""
    return isinstance(data, dict) and "images" in data and "annotations" in data


def _box_centre(box: object) -> tuple[float, float] | None:
    """The centre of a [x, y, width, height] box that has a size."""
    try:
        x, y, w, h = (float(v) for v in box)
    except (TypeError, ValueError, OverflowError):
        return None
    return (x + w / 2, y + h / 2) if w > 0 and h > 0 else None


def _corners(box: object) -> object:
    """A [x, y, width, height] box as the corners [x0, y0, x1, y1] an object keeps; anything that is not four
    numbers is returned as it is, so that a box written but unreadable is counted and a missing one is not."""
    try:
        x, y, w, h = (float(v) for v in box)
    except (TypeError, ValueError, OverflowError):
        return box
    return [x, y, x + w, y + h]


def _outline_centre(segmentation: object) -> tuple[float, float] | None:
    """The centre of a polygon segmentation, [[x1, y1, x2, y2, ...], ...], over all its pieces."""
    if not isinstance(segmentation, list) or not segmentation:
        return None
    if not all(isinstance(ring, list) and len(ring) >= 6 and len(ring) % 2 == 0 for ring in segmentation):
        return None
    try:
        return polygon_centre([[[ring[i:i + 2] for i in range(0, len(ring), 2)]] for ring in segmentation])
    except ValueError:
        return None


def _pairs(ring: object) -> object:
    """A COCO polygon [x1, y1, x2, y2, ...] as points [[x1, y1], ...]; anything else as it is, to be passed over."""
    if isinstance(ring, list) and len(ring) % 2 == 0:
        return [ring[i:i + 2] for i in range(0, len(ring), 2)]
    return ring


def _polygons(segmentation: list) -> _Segmentation:
    """A polygon segmentation: its centre as before, and the outline of its largest piece that can be read."""
    largest = largest_ring([_pairs(ring) for ring in segmentation])
    outline = None if largest is None else made_outline(largest)
    return _Segmentation(_outline_centre(segmentation), outline, unread_outline=outline is None)


def _mask(segmentation: dict, allowance: int) -> _Segmentation:
    """A run-length mask: the middle of its pixels, and the traced outline of its largest piece, when decoding it
    costs no more than allowance pixels."""
    try:
        window, left, top = decode_rle(segmentation, allowance)
    except OverBudget:
        return _Segmentation(over_budget=True)
    except ValueError:
        return _Segmentation(unread_mask=True)
    rows, columns = np.nonzero(window)
    centre = (float(columns.mean()) + left + PIXEL_MIDDLE, float(rows.mean()) + top + PIXEL_MIDDLE)
    traced = trace(window)  # None for a piece too thin to enclose anything
    outline = None if traced is None else made_outline(traced + (left + PIXEL_MIDDLE, top + PIXEL_MIDDLE))
    decoded = int(segmentation["size"][0]) * window.shape[1]  # the whole height of every column spanned
    return _Segmentation(centre, outline, decoded=decoded)


def _segmentation(raw: object, allowance: int) -> _Segmentation:
    """What an annotation's segmentation gives; nothing when it has none. allowance is the pixels a run-length
    mask may still decode."""
    if raw is None or raw == [] or raw == {}:
        return _Segmentation()
    if isinstance(raw, dict):
        return _mask(raw, allowance)
    if isinstance(raw, list):
        return _polygons(raw)
    return _Segmentation(unread_outline=True)


def _lists(path: Path, data: object) -> tuple[list, list, list]:
    """The images, annotations and categories, checked to be lists of objects."""
    if looks_like(data):
        found = [data.get("images"), data.get("annotations"), data.get("categories", [])]
        if all(isinstance(part, list) and all(isinstance(item, dict) for item in part) for part in found):
            return found[0], found[1], found[2]
    raise AnnotationError(f"{path.name}: not a COCO file; it needs lists called images and annotations")


def _size(image: dict) -> tuple[int, int] | None:
    """The (width, height) an image entry states, if it states one."""
    width, height = image.get("width"), image.get("height")
    return (width, height) if isinstance(width, int) and isinstance(height, int) else None


def _unread_masks(name: str, number: int) -> str:
    """The warning for run-length masks that could not be read, whose objects keep their boxes."""
    if number == 1:
        return f"{name}: 1 mask could not be read, so its object is kept without an outline"
    return f"{name}: {number} masks could not be read, so their objects are kept without outlines"


def _over_budget(name: str, number: int) -> str:
    """The warning for run-length masks left undecoded past the file's budget, whose objects keep their boxes."""
    if number == 1:
        return (f"{name}: 1 mask was not traced, because the file's masks together are too large to trace, so its "
                "object keeps only its box")
    return (f"{name}: {number} masks were not traced, because the file's masks together are too large to trace, so "
            "their objects keep only their boxes")


def _budget(images: list[dict]) -> int:
    """The pixels one file's run-length masks may decode together: RLE_BUDGET times its largest picture. A
    picture is counted at most as large as one mask may be, so a stated size cannot lift the budget without end."""
    areas = [min(width * height, MAX_WINDOW) for width, height in filter(None, map(_size, images))]
    return RLE_BUDGET * max([SMALLEST_PICTURE, *areas])


def read(path: Path, cls: str | None) -> Reading:
    """Every image the file lists, with its objects. cls names objects whose category is unknown."""
    images, annotations, categories = _lists(path, load_json(path))
    names = {str(c.get("id")): class_name(c.get("name")) for c in categories}
    listed = {str(i["id"]): i for i in images if "id" in i and class_name(i.get("file_name"))}
    marks: dict[str, list[dict]] = {key: [] for key in listed}
    default = cls or DEFAULT_CLASS
    unplaced, orphans, unnamed, unread, unread_masks, over, lost = 0, 0, 0, 0, 0, 0, set()
    allowance = _budget(images)
    for item in annotations:
        key = str(item.get("image_id"))
        if key not in listed:
            orphans += 1
            continue
        shape = _segmentation(item.get("segmentation"), allowance)
        # Once the budget is spent no mask is decoded any more, so the file's cost stays bounded
        allowance = 0 if shape.over_budget else allowance - shape.decoded
        centre = _box_centre(item.get("bbox")) or shape.centre  # the box's centre first, as always
        category = names.get(str(item.get("category_id")))
        point = mark(*centre, category or default) if centre else None
        if point is None:
            unplaced += 1
            lost.add(key)
            continue
        found, dropped = with_shapes(point, _corners(item.get("bbox")), shape.outline)
        unread += dropped + shape.unread_outline
        unread_masks += shape.unread_mask
        over += shape.over_budget
        unnamed += category is None
        marks[key].append(found)
    warnings = []
    if unplaced:
        warnings.append(f"{path.name}: skipped {counted(unplaced, 'object')} with no box or outline to place")
    if orphans:
        warnings.append(f"{path.name}: skipped {counted(orphans, 'object')} whose picture the file does not list")
    if unnamed:
        warnings.append(f"{path.name}: {counted(unnamed, 'object')} without a category, imported as '{default}'")
    if unread:
        warnings.append(unread_shapes(path.name, unread))
    if unread_masks:
        warnings.append(_unread_masks(path.name, unread_masks))
    if over:
        warnings.append(_over_budget(path.name, over))
    # A picture whose every object was skipped is left out: it is not a picture with nothing on it.
    entries = tuple(Entry(str(listed[key]["file_name"]), tuple(found), path, size=_size(listed[key]))
                    for key, found in marks.items() if found or key not in lost)
    if not entries:
        raise AnnotationError(f"{path.name}: lists no picture with objects that can be placed")
    return Reading(entries, tuple(warnings))
