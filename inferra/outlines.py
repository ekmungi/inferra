"""Outline geometry: simplifying a closed outline, checking outlines and boxes that other tools wrote, ring areas
and tracing the outline of a mask.

An outline is a list of at least 3 [x, y] points in picture pixels, closed without its first point written again.
A box is [x0, y0, x1, y1] with x0 < x1 and y0 < y1. Neither ever decides an object's centre, so matching and
scores do not depend on them.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import chain

import cv2
import numpy as np

TOLERANCE = 1.0  # pixels: a point closer than this to the line through the points kept around it is left out
MAX_POINTS = 200  # an outline keeps at most this many points, so annotation files stay small and draw quickly
MAX_INPUT = 1_000_000  # points; a longer outline is refused, because checking it alone would take seconds
MAX_COORDINATE = 1e9  # pixels: far beyond any picture, and small enough that products of two stay exact enough
DENSE = 20_000  # points; a longer ring is thinned evenly before simplifying, which bounds the work
DECIMALS = 2  # coordinates are kept to a hundredth of a pixel
FLAT = 1e-9  # pixels; points no further than this from one line enclose nothing
BISECTION_STEPS = 20  # tolerances tried between one that keeps too many points and its double that keeps too few
_PLAIN = frozenset((int, float))  # the types JSON numbers are read as; true and false are of type bool


def _is_number(value: object) -> bool:
    """Whether a value is a number as JSON writes one; true, false and numbers written as text are not."""
    return isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, (bool, np.bool_))


def _points(raw: object) -> np.ndarray | None:
    """Raw points as an (n, 2) float array of finite coordinates within any picture, or None when they are not.

    A point is [x, y], or [x, y, z] as GeoJSON may write it, with numbers for x and y.
    """
    if isinstance(raw, np.ndarray):
        if raw.ndim != 2 or raw.shape[1] not in (2, 3) or raw.dtype.kind not in "iuf":
            return None
        points = raw[:, :2].astype(float)
    elif isinstance(raw, (list, tuple)) and len(raw) <= MAX_INPUT:
        if not all(isinstance(p, (list, tuple)) and 2 <= len(p) <= 3 for p in raw):
            return None
        xs, ys = [p[0] for p in raw], [p[1] for p in raw]
        # exact types first: this runs for every outline of every file read, and most coordinates are plain numbers
        if not all(type(v) in _PLAIN or _is_number(v) for v in chain(xs, ys)):
            return None
        points = np.array([xs, ys], dtype=float).T.reshape(-1, 2)
    else:
        return None
    if not (np.isfinite(points).all() and (np.abs(points) <= MAX_COORDINATE).all()):
        return None
    return points


def _flat(points: np.ndarray) -> bool:
    """Whether every point lies on one straight line, so that the ring encloses nothing."""
    offsets = points - points[0]
    far = offsets[int(np.argmax(np.hypot(offsets[:, 0], offsets[:, 1])))]
    length = math.hypot(float(far[0]), float(far[1]))
    if length == 0:
        return True
    return bool((np.abs(far[0] * offsets[:, 1] - far[1] * offsets[:, 0]) / length).max() <= FLAT)


def _ring(raw: object) -> np.ndarray | None:
    """Points as a closed ring, rounded, without repeated neighbours or the first point written again at the end.

    None when the points are malformed, fewer than 3 once repeats are gone, or all on one line.
    """
    points = _points(raw)
    if points is None:
        return None
    points = np.round(points, DECIMALS)
    if len(points) > 1:
        points = points[np.r_[True, (np.diff(points, axis=0) != 0).any(axis=1)]]
    while len(points) > 1 and np.array_equal(points[0], points[-1]):
        points = points[:-1]
    if len(points) < 3 or _flat(points):
        return None
    return points


def _listed(points: np.ndarray) -> list[list[float]]:
    """An (n, 2) array of rounded coordinates as the [[x, y], ...] lists a JSON file holds."""
    return points.tolist()


def _keep(points: np.ndarray, tolerance: float, budget: int) -> np.ndarray | None:
    """Which points Douglas-Peucker keeps on an open line, its ends always; None as soon as more than budget are.

    Iterative, so a long contour cannot exhaust the stack, and stopping early bounds the work of a tolerance that
    is too small.
    """
    keep = np.zeros(len(points), dtype=bool)
    keep[[0, -1]] = True
    kept = 2
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        if end - start < 2:
            continue
        a = points[start]
        inner = points[start + 1:end] - a
        dx, dy = points[end] - a
        length = math.hypot(dx, dy)
        far = (np.hypot(inner[:, 0], inner[:, 1]) if length == 0 else
               np.abs(dx * inner[:, 1] - dy * inner[:, 0]) / length)
        i = int(np.argmax(far))
        if far[i] > tolerance:
            middle = start + 1 + i
            keep[middle] = True
            kept += 1
            if kept > budget:
                return None
            stack += [(start, middle), (middle, end)]
    return keep


def _kept(first_line: np.ndarray, back_line: np.ndarray, tolerance: float, budget: int) -> np.ndarray | None:
    """The points both halves of a ring keep at a tolerance, in ring order; None when more than budget remain."""
    first = _keep(first_line, tolerance, budget)
    back = None if first is None else _keep(back_line, tolerance, budget - int(first.sum()) + 2)
    return None if back is None else np.vstack([first_line[first], back_line[back][1:-1]])


def _between(lines: tuple[np.ndarray, np.ndarray], many: float, few: float, max_points: int) -> np.ndarray:
    """A ring's points at a tolerance between many, which keeps more than max_points, and few, which keeps fewer
    than 3, found by halving the gap at most BISECTION_STEPS times. When no tolerance tried keeps 3 to max_points
    points, the points kept at many are thinned evenly to max_points."""
    for _ in range(BISECTION_STEPS):
        middle = (many + few) / 2
        kept = _kept(*lines, middle, max_points)
        if kept is None:
            many = middle
        elif len(kept) < 3:
            few = middle
        else:
            return kept
    every = _kept(*lines, many, len(lines[0]) + len(lines[1]))  # no limit: every point this tolerance keeps
    return every[np.linspace(0, len(every) - 1, max_points).round().astype(int)]


def _reduce(ring: np.ndarray, tolerance: float, max_points: int) -> list[list[float]] | None:
    """A checked ring simplified, doubling the tolerance until at most max_points remain; None below 3 points.

    A comb-like ring can keep more than max_points at one tolerance and fewer than 3 at its double; a tolerance
    in between is then looked for, so a ring that kept many points still gives an outline.
    """
    max_points = max(int(max_points), 3)
    if len(ring) > DENSE:  # thin evenly first: at most max_points remain anyway, so the detail lost cannot show
        ring = ring[np.linspace(0, len(ring) - 1, DENSE).round().astype(int)]
    far = int(np.argmax(np.hypot(*(ring - ring[0]).T)))  # split the ring at the point furthest from its first
    if far == 0:
        return None
    lines = (ring[: far + 1], np.vstack([ring[far:], ring[:1]]))
    too_many = None  # the last tolerance that kept more than max_points
    while True:
        kept = _kept(*lines, tolerance, max_points)
        if kept is None:
            too_many = tolerance
            tolerance = tolerance * 2 if tolerance > 0 else TOLERANCE
            continue
        if len(kept) >= 3:
            return _listed(kept)
        return None if too_many is None else _listed(_between(lines, too_many, tolerance, max_points))


def simplify(points: object, tolerance: float = TOLERANCE, max_points: int = MAX_POINTS) -> list[list[float]] | None:
    """A closed outline without the points closer than tolerance to the line through the points kept around them.

    The tolerance doubles until at most max_points remain. None when the points are not an outline (see
    clean_outline) or when fewer than 3 remain, as for a sliver thinner than the tolerance.
    """
    ring = _ring(points)
    return None if ring is None else _reduce(ring, tolerance, max_points)


def made_outline(points: object) -> list[list[float]] | None:
    """The outline an importer stores for points it read or traced: simplified, or kept as given when the object
    is too small to simplify (a 1-pixel square has no point further than the tolerance). None when the points are
    not an outline (see clean_outline)."""
    return simplify(points) or clean_outline(points)


def clean_outline(raw: object) -> list[list[float]] | None:
    """An outline read from a file or a model, or None when it is not one.

    Refused: anything but a list of [x, y] numbers (text, true or false, NaN and infinity included), coordinates
    beyond any picture, more than MAX_INPUT points, and fewer than 3 distinct points or all of them on one line.
    Repaired: the first point written again at the end and repeated neighbouring points are removed, coordinates
    are rounded to a hundredth of a pixel, and an outline of more than MAX_POINTS points is simplified. A ring that
    touches or crosses itself is kept as it is. An outline of at most MAX_POINTS points keeps every point, so
    reading a file twice gives the same outline.
    """
    ring = _ring(raw)
    if ring is None:
        return None
    return _reduce(ring, TOLERANCE, MAX_POINTS) if len(ring) > MAX_POINTS else _listed(ring)


def clean_box(raw: object) -> list[float] | None:
    """A box [x0, y0, x1, y1] read from a file or a model, or None when it is not one.

    It needs four numbers, finite and within any picture, and a width and a height. Corners given the other way
    round are put in order, and coordinates are rounded to a hundredth of a pixel.
    """
    if not isinstance(raw, (list, tuple, np.ndarray)) or len(raw) != 4 or not all(_is_number(v) for v in raw):
        return None
    x0, y0, x1, y1 = (round(float(v), DECIMALS) for v in raw)
    if not all(math.isfinite(v) and abs(v) <= MAX_COORDINATE for v in (x0, y0, x1, y1)):
        return None
    (left, right), (top, bottom) = sorted((x0, x1)), sorted((y0, y1))
    return [left, top, right, bottom] if left < right and top < bottom else None


def outline_box(outline: Sequence) -> list[float]:
    """The smallest box [x0, y0, x1, y1] that holds every point of a checked outline."""
    xy = np.asarray(outline, dtype=float)
    return [float(xy[:, 0].min()), float(xy[:, 1].min()), float(xy[:, 0].max()), float(xy[:, 1].max())]


def ring_area(ring: object) -> float:
    """The area a ring encloses, whichever way it runs; 0 for a ring that cannot be read."""
    points = _ring(ring)
    if points is None:
        return 0.0
    here = points - points[0]  # work near zero, so whole-slide coordinates keep their precision
    after = np.roll(here, -1, axis=0)
    return abs(float((here[:, 0] * after[:, 1] - after[:, 0] * here[:, 1]).sum())) / 2


def largest_ring(rings: Sequence) -> list | None:
    """The ring, as given, that encloses the largest area; rings that cannot be read are passed over.

    For a MultiPolygon, pass the outer ring of each polygon. None when no ring encloses any area.
    """
    if not isinstance(rings, (list, tuple)):
        return None
    best, best_area = None, 0.0
    for ring in rings:
        area = ring_area(ring)
        if area > best_area:
            best, best_area = ring, area
    return best


def trace(mask: np.ndarray) -> np.ndarray | None:
    """The outer outline of a mask's largest piece, as an (n, 2) array of column and row indices.

    Every pixel that is not zero is part of the mask. The largest piece is the one enclosing the most area, ties
    going to the one with more points. None for an empty mask, or when the piece has fewer than 3 points, as a
    single pixel or a line one pixel wide does. Raises ValueError when the mask is not two-dimensional.
    """
    pixels = np.asarray(mask)
    if pixels.ndim != 2:
        raise ValueError("a mask to trace must be a two-dimensional array of pixels")
    if not pixels.any():
        return None
    found = cv2.findContours((pixels != 0).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contours = found[-2]  # OpenCV 3 also returns the picture first; 4 returns (contours, hierarchy)
    if not contours:
        return None
    best = max(contours, key=lambda contour: (cv2.contourArea(contour), len(contour)))
    return best.reshape(-1, 2) if len(best) >= 3 else None
