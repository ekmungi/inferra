"""Run a model on a region of a picture, a slide or a video frame, and return what it found in image pixels.

A model whose card declares outputs (inferra.outputs) may also give labels, areas, numbers and heat maps for what it was shown
(inferra.beside_objects); a run that covers the whole picture is the only one whose label or number can be compared
with the picture's reference.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable

import numpy as np

from inferra.beside_objects import Shown, beside, split
from inferra.outlines import clean_outline
from inferra.plugins import ModelSpec, accepts_cancel
from inferra.tiling import Cancelled

log = logging.getLogger(__name__)

# About 4,096 x 4,096 pixels at the model's scale. A larger region makes a run slow and its
# results heavy for the page, so the page is asked for a smaller one.
MAX_PIXELS = 4096 * 4096
# Pixels read around the region at the model's scale, so objects on the region's edge are judged with
# their surroundings in view; objects whose centre lies outside the region are dropped.
CONTEXT = 32
MAX_FRAMES = 5000  # the most frames one range run may take


class RegionTooLarge(ValueError):
    """The region would take too long; the message says what to do."""


def scale_factor(source, spec: ModelSpec) -> float:
    """How many image pixels make one model pixel: the two resolutions' ratio when both are known, else 1."""
    if spec.mpp and source.mpp:
        return spec.mpp / source.mpp
    return 1.0


def clip(source, x: float, y: float, w: float, h: float) -> tuple[int, int, int, int]:
    """The part of the rectangle inside the image, as (x0, y0, x1, y1). Raises ValueError when nothing is left."""
    x0, y0 = max(0, int(x)), max(0, int(y))
    x1, y1 = min(source.width, int(math.ceil(x + w))), min(source.height, int(math.ceil(y + h)))
    if x1 <= x0 or y1 <= y0:
        raise ValueError("The region lies outside the image. Draw it on the image.")
    return x0, y0, x1, y1


def check_size(source, spec: ModelSpec, box: tuple[int, int, int, int], max_pixels: int = MAX_PIXELS) -> float:
    """The scale factor for the run. Raises RegionTooLarge when the region is too large for one run."""
    factor = scale_factor(source, spec)
    x0, y0, x1, y1 = box
    if (x1 - x0) / factor * (y1 - y0) / factor > max_pixels:
        side = round(math.sqrt(max_pixels) * factor)
        raise RegionTooLarge(f"This region is too large for one run. Draw a region of at most about {side:,} × {side:,} pixels, "
                             "or zoom in and run on what is on screen.")
    return factor


def count(objects: list[dict], classes) -> dict:
    """Objects per class, listing every class of the model even when its count is zero."""
    counts = {name: 0 for name in classes}
    for item in objects:
        counts[item["cls"]] = counts.get(item["cls"], 0) + 1
    return counts


def _outline(raw: object, left: float, top: float, sx: float, sy: float) -> list[list[float]] | None:
    """A model's outline mapped into image pixels as its centre is, or None when it is not an outline (see
    inferra.outlines.clean_outline, which also cuts one of more than 200 points)."""
    checked = clean_outline(raw)
    if checked is None:
        return None
    return clean_outline(np.asarray(checked) * (sx, sy) + (left, top))


def _given(raw: object) -> bool:
    """Whether a model gave an outline at all: null and an empty list or array are none."""
    if raw is None:
        return False
    try:
        return len(raw) > 0
    except TypeError:  # a number or another single value: given, but not an outline
        return True


def _clean(item: dict, left: float, top: float, sx: float, sy: float) -> tuple[dict, bool]:
    """One object in image pixels, with only the fields the page uses, and whether it gave an outline that could
    not be read, which is then left out."""
    out = {"x": round(left + float(item["x"]) * sx, 2), "y": round(top + float(item["y"]) * sy, 2),
           "cls": str(item.get("cls", "object")), "score": round(float(item.get("score", 1.0)), 3)}
    box = item.get("box")
    if box is not None and len(box) == 4:
        x0, y0, x1, y1 = (float(v) for v in box)
        out["box"] = [round(left + x0 * sx, 2), round(top + y0 * sy, 2), round(left + x1 * sx, 2), round(top + y1 * sy, 2)]
    raw = item.get("outline")
    if not _given(raw):
        return out, False
    outline = _outline(raw, left, top, sx, sy)
    return ({**out, "outline": outline}, False) if outline is not None else (out, True)


def _unread_warning(count: int) -> str:
    """What a run says when the model gave outlines that could not be read."""
    if count == 1:
        return "1 outline from the model could not be read, so its object is kept without it."
    return f"{count:,} outlines from the model could not be read, so their objects are kept without them."


def detect_region(source, detector, spec: ModelSpec, x: float, y: float, w: float, h: float, frame: int = 0,
                  cancel: Callable[[], bool] | None = None, max_pixels: int = MAX_PIXELS, report: bool = True) -> dict:
    """Run a model on the rectangle (x, y, w, h), in full-resolution image pixels, of one frame.

    Returns {"objects", "counts", "area_mm2", "seconds", "region", "frame", "warnings"}. Each object is
    {"x", "y", "cls", "score"} and maybe "box" and "outline", in image pixels. An outline the model gave that
    cannot be read is left out, its object kept, and a warning says so. area_mm2 is None when the image
    has no known resolution. For a model whose card declares outputs the result also holds what it gave beside the
    objects and "whole", whether the run covered the whole picture (inferra.beside_objects.beside).
    Raises ValueError when the rectangle misses the image, RegionTooLarge when it is too large, and Cancelled
    when a newer run cancels this one.
    """
    started = time.perf_counter()
    x0, y0, x1, y1 = clip(source, x, y, w, h)
    factor = check_size(source, spec, (x0, y0, x1, y1), max_pixels)
    stage = getattr(cancel, "stage", None) if report else None
    if stage is not None:
        stage("reading")
    # The context reaches only as far as the image goes: padding beyond its edge would look like content
    margin = round(CONTEXT * factor)
    left, top = max(0, x0 - margin), max(0, y0 - margin)
    width, height = min(source.width, x1 + margin) - left, min(source.height, y1 + margin) - top
    image = source.read(left, top, width, height, factor=factor, frame=frame)
    sx, sy = width / image.shape[1], height / image.shape[0]
    if stage is not None:
        stage("finding")
    answer = detector.detect(image, cancel=cancel) if accepts_cancel(detector) else detector.detect(image)
    if cancel is not None and cancel():
        raise Cancelled()
    found, given = split(answer)
    kept = [(o, bad) for o, bad in (_clean(item, left, top, sx, sy) for item in found) if x0 <= o["x"] < x1 and y0 <= o["y"] < y1]
    objects = [o for o, _ in kept]
    unread = sum(bad for _, bad in kept)
    warnings = [*spec.notes(), *([_unread_warning(unread)] if unread else [])]
    if unread:
        log.warning("model %s: %s", spec.id, warnings[-1])
    area = (x1 - x0) * source.mpp / 1000 * (y1 - y0) * source.mpp / 1000 if source.mpp else None
    region = (x0, y0, x1, y1)
    shown = Shown((left, top, left + width, top + height), region, region == (0, 0, source.width, source.height),
                  (image.shape[1], image.shape[0]))
    also, dropped = beside(given, spec, shown)
    for text in dropped:
        log.warning("model %s: %s", spec.id, text)
    return {"objects": objects, "counts": count(objects, spec.classes), "area_mm2": area,
            "seconds": round(time.perf_counter() - started, 3), "region": [x0, y0, x1 - x0, y1 - y0], "frame": frame,
            "warnings": [*warnings, *dropped], **also}


def frame_numbers(source, start: int, end: int, step: int) -> list[int]:
    """The frames from start to end (both included) every step frames. Raises ValueError for a bad range."""
    if step < 1:
        raise ValueError("The step between frames must be at least 1.")
    start, end = max(0, start), min(source.frames - 1, end)
    if end < start:
        raise ValueError("The range holds no frames: its first frame comes after its last.")
    frames = list(range(start, end + 1, step))
    if len(frames) > MAX_FRAMES:
        raise ValueError(f"A range may hold at most {MAX_FRAMES:,} frames; this one holds {len(frames):,}. Take every few frames.")
    return frames


def detect_frames(source, detector, spec: ModelSpec, frames: list[int], x: float, y: float, w: float, h: float,
                  cancel: Callable[[], bool] | None = None, max_pixels: int = MAX_PIXELS) -> dict:
    """Run a model on the same region of several frames, in order. Returns {"frames": [result per frame], "seconds"}."""
    started = time.perf_counter()
    check_size(source, spec, clip(source, x, y, w, h), max_pixels)
    stage = getattr(cancel, "stage", None)
    progress = getattr(cancel, "progress", None)
    if stage is not None:
        stage("frames")
    # Within a frame the model may still check for a cancel, but its own progress would hide the frames' progress
    stop = (lambda: cancel()) if cancel is not None else None
    results = []
    for done, frame in enumerate(frames):
        if cancel is not None and cancel():
            raise Cancelled()
        if frame >= source.frames:
            break  # the video turned out shorter than its stated frame count
        try:
            found = detect_region(source, detector, spec, x, y, w, h, frame=frame, cancel=stop, max_pixels=max_pixels, report=False)
            results.append({key: value for key, value in found.items() if key not in ("areas", "heat")})  # a range of frames keeps no maps
        except ValueError:
            if frame >= source.frames:  # this frame was past the real end, and the count is now corrected
                break
            raise
        if progress is not None:
            progress(done + 1, len(frames))
    return {"frames": results, "seconds": round(time.perf_counter() - started, 3)}
