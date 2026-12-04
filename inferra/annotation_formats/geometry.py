"""The centre of an outlined object: the area-weighted centroid of its polygons, holes taken out."""

from __future__ import annotations

import numpy as np

NO_AREA = 1e-9  # square pixels; below this an outline is a line or a dot


def _vertices(ring: object) -> np.ndarray:
    """A ring as an (n, 2) array. Raises ValueError when it is not a list of finite (x, y) points."""
    try:
        points = np.asarray(ring, dtype=float)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("an outline holds something that is not a point") from None
    if points.ndim != 2 or points.shape[0] < 1 or points.shape[1] < 2 or not np.isfinite(points[:, :2]).all():
        raise ValueError("an outline is not a list of (x, y) points")
    return points[:, :2]


def _area_and_centre(points: np.ndarray) -> tuple[float, np.ndarray]:
    """One ring's area (never negative) and centroid, by the shoelace formula."""
    origin = points[0]  # work near zero, so whole-slide coordinates keep their precision
    here = points - origin
    after = np.roll(here, -1, axis=0)
    cross = here[:, 0] * after[:, 1] - after[:, 0] * here[:, 1]
    area = cross.sum() / 2
    if abs(area) <= NO_AREA:
        return 0.0, origin
    centre = ((here + after) * cross[:, None]).sum(axis=0) / (6 * area)
    return abs(area), centre + origin


def polygon_centre(polygons: list) -> tuple[float, float]:
    """The centre of one object made of polygons, each [outer ring, hole, ...].

    An outline without area (a line or a dot) gets the mean of its points. Raises ValueError for
    polygons that are not lists of points.
    """
    if not isinstance(polygons, list) or not polygons or not all(isinstance(p, list) and p for p in polygons):
        raise ValueError("an object has no outline")
    total, weighted, outer = 0.0, np.zeros(2), []
    for rings in polygons:
        for index, ring in enumerate(rings):
            points = _vertices(ring)
            area, centre = _area_and_centre(points)
            sign = 1 if index == 0 else -1  # every ring after the first is a hole
            total += sign * area
            weighted = weighted + sign * area * centre
            if index == 0:
                outer.append(points)
    x, y = weighted / total if total > NO_AREA else np.unique(np.concatenate(outer), axis=0).mean(axis=0)
    return float(x), float(y)
