"""Read QuPath's GeoJSON, one file per picture: points stay points, and an outlined object is placed at its
centroid and keeps as its outline the outer ring of its polygon, or of the largest polygon of a MultiPolygon."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from inferra.annotation_formats.common import (
    DEFAULT_CLASS, AnnotationError, Entry, Reading, class_name, counted, load_json, mark, unread_shapes, with_shapes,
)
from inferra.annotation_formats.geometry import polygon_centre
from inferra.outlines import largest_ring, made_outline


def looks_like(data: object) -> bool:
    """Whether JSON content is GeoJSON: a FeatureCollection, one Feature or a list of features."""
    if isinstance(data, list):
        return bool(data) and isinstance(data[0], dict) and data[0].get("type") == "Feature"
    return isinstance(data, dict) and data.get("type") in ("FeatureCollection", "Feature")


def _features(path: Path, data: object) -> list:
    """The features, whichever of the three shapes the file has."""
    if isinstance(data, dict) and data.get("type") == "Feature":
        return [data]
    if isinstance(data, dict) and data.get("type") == "FeatureCollection":
        data = data.get("features")
    if isinstance(data, list) and all(isinstance(item, dict) for item in data):
        return data
    raise AnnotationError(f"{path.name}: not GeoJSON; it needs a FeatureCollection, a Feature or a list of features")


def _class_of(feature: dict) -> str | None:
    """The class QuPath gave: classification.name (or .names), else classification text, else name."""
    properties = feature.get("properties")
    if not isinstance(properties, dict):
        return None
    given = properties.get("classification")
    if isinstance(given, dict):
        parts = given.get("names")
        given = given.get("name") or (": ".join(map(str, parts)) if isinstance(parts, list) else None)
    return class_name(given) or class_name(properties.get("name"))


def _centres(kind: object, coordinates: object) -> list:
    """The points one geometry stands for. Raises ValueError for a shape or coordinates not read."""
    if kind == "Point":
        return [coordinates]
    if kind == "MultiPoint" and isinstance(coordinates, list):
        return coordinates
    if kind == "Polygon":
        return [polygon_centre([coordinates])]
    if kind == "MultiPolygon":
        return [polygon_centre(coordinates)]
    raise ValueError(str(kind))


def _outer_ring(kind: object, coordinates: object) -> object:
    """The ring an outlined geometry keeps: a Polygon's outer ring, or the outer ring of a MultiPolygon's largest
    polygon (holes left out); None when there is none to read."""
    if kind == "Polygon":
        return coordinates[0] if isinstance(coordinates, list) and coordinates else None
    polygons = coordinates if isinstance(coordinates, list) else []
    return largest_ring([polygon[0] for polygon in polygons if isinstance(polygon, list) and polygon])


def _outline(kind: object, coordinates: object) -> tuple[list | None, int]:
    """The outline of an outlined geometry, and 1 when it has one that cannot be read; (None, 0) for points."""
    if kind not in ("Polygon", "MultiPolygon"):
        return None, 0
    ring = _outer_ring(kind, coordinates)
    outline = None if ring is None else made_outline(ring)
    return outline, int(outline is None)


def _placed(feature: dict, cls: str) -> tuple[list[dict], int]:
    """One feature's marks, with its outline when it has one, and how many outlines could not be read; no marks
    when it has no shape that can be placed."""
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict):
        return [], 0
    kind, coordinates = geometry.get("type"), geometry.get("coordinates")
    try:
        centres = _centres(kind, coordinates)
    except ValueError:
        return [], 0
    found = [mark(p[0], p[1], cls) for p in centres if isinstance(p, (list, tuple)) and len(p) >= 2]
    found = [m for m in found if m]
    if not found:
        return [], 0
    outline, unread = _outline(kind, coordinates)
    return [with_shapes(m, outline=outline)[0] for m in found], unread


def _shape(feature: dict) -> str:
    """A feature's geometry type, for the warning about the ones left out."""
    geometry = feature.get("geometry")
    return str(geometry.get("type")) if isinstance(geometry, dict) else "shapeless"


def read(path: Path, cls: str | None) -> Reading:
    """One picture's objects. cls names objects that carry no class."""
    features = _features(path, load_json(path))
    default = cls or DEFAULT_CLASS
    marks, skipped, unnamed, unread = [], Counter(), 0, 0
    for feature in features:
        named = _class_of(feature)
        found, unreadable = _placed(feature, named or default)
        if not found:
            skipped[_shape(feature)] += 1
            continue
        unnamed += named is None
        unread += unreadable
        marks.extend(found)
    if features and not marks:
        raise AnnotationError(f"{path.name}: none of its {counted(len(features), 'object')} is a point or an "
                              "outline that can be read")
    warnings = [f"{path.name}: skipped {counted(number, f'{shape} object')}; only points and outlines are imported"
                for shape, number in skipped.items()]
    if unnamed:
        warnings.append(f"{path.name}: {counted(unnamed, 'object')} without a class, imported as '{default}'")
    if unread:
        warnings.append(unread_shapes(path.name, unread))
    return Reading((Entry(path.stem, tuple(marks), path),), tuple(warnings))
