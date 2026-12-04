"""Read a COCO JSON file: each object becomes a mark at its box's centre, or else its outline's."""

from __future__ import annotations

from pathlib import Path

from inferra.annotation_formats.common import (
    DEFAULT_CLASS, AnnotationError, Entry, Reading, class_name, counted, load_json, mark,
)
from inferra.annotation_formats.geometry import polygon_centre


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


def _outline_centre(segmentation: object) -> tuple[float, float] | None:
    """The centre of a polygon segmentation, [[x1, y1, x2, y2, ...], ...]; None for crowd (RLE) data."""
    if not isinstance(segmentation, list) or not segmentation:
        return None
    if not all(isinstance(ring, list) and len(ring) >= 6 and len(ring) % 2 == 0 for ring in segmentation):
        return None
    try:
        return polygon_centre([[[ring[i:i + 2] for i in range(0, len(ring), 2)]] for ring in segmentation])
    except ValueError:
        return None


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


def read(path: Path, cls: str | None) -> Reading:
    """Every image the file lists, with its objects. cls names objects whose category is unknown."""
    images, annotations, categories = _lists(path, load_json(path))
    names = {str(c.get("id")): class_name(c.get("name")) for c in categories}
    listed = {str(i["id"]): i for i in images if "id" in i and class_name(i.get("file_name"))}
    marks: dict[str, list[dict]] = {key: [] for key in listed}
    default = cls or DEFAULT_CLASS
    unplaced, orphans, unnamed, lost = 0, 0, 0, set()
    for item in annotations:
        key = str(item.get("image_id"))
        if key not in listed:
            orphans += 1
            continue
        centre = _box_centre(item.get("bbox")) or _outline_centre(item.get("segmentation"))
        category = names.get(str(item.get("category_id")))
        point = mark(*centre, category or default) if centre else None
        if point is None:
            unplaced += 1
            lost.add(key)
            continue
        unnamed += category is None
        marks[key].append(point)
    warnings = []
    if unplaced:
        warnings.append(f"{path.name}: skipped {counted(unplaced, 'object')} with no box or outline to place")
    if orphans:
        warnings.append(f"{path.name}: skipped {counted(orphans, 'object')} whose picture the file does not list")
    if unnamed:
        warnings.append(f"{path.name}: {counted(unnamed, 'object')} without a category, imported as '{default}'")
    # A picture whose every object was skipped is left out: it is not a picture with nothing on it.
    entries = tuple(Entry(str(listed[key]["file_name"]), tuple(found), path, size=_size(listed[key]))
                    for key, found in marks.items() if found or key not in lost)
    if not entries:
        raise AnnotationError(f"{path.name}: lists no picture with objects that can be placed")
    return Reading(entries, tuple(warnings))
