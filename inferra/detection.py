"""Run a model on a region of a picture, a slide or a video frame, and return what it found in image pixels.

A model whose card declares outputs (inferra.outputs) may also give labels for what it was shown; a run that
covers the whole picture is the only one whose label can be compared with the picture's reference label. It may
also give areas, a map of class numbers for the picture it was shown, of which the run keeps the region's part.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Mapping

import numpy as np

from inferra.area_results import run_areas
from inferra.labels import clean_labels
from inferra.outlines import clean_outline
from inferra.outputs import LABEL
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


def _dropped_warning(count: int) -> str:
    """What a run says when the model gave labels its card does not declare."""
    if count == 1:
        return "1 label from the model was dropped, because the model's card does not declare its output or its class."
    return (f"{count:,} labels from the model were dropped, because the model's card does not declare their output "
            "or their class.")


def declared_labels(raw: object, spec: ModelSpec) -> tuple[dict, int]:
    """The labels a model gave that its card declares, and how many were dropped: one that cannot be read, one
    for an output the card does not declare as a label, and one whose class is not among the output's classes."""
    labels, dropped = clean_labels(raw)
    declared = {output.name: output.classes for output in spec.outputs if output.kind == LABEL}
    kept = {name: label for name, label in labels.items() if name in declared and label["cls"] in declared[name]}
    return kept, dropped + len(labels) - len(kept)


def _found(answer: object) -> tuple[list, object, object]:
    """A model's objects, its labels and its areas (None without any): detect returns the list of objects, or an
    object {"objects": [...], "labels": {...}, "areas": {...}} when the model also gives labels or areas."""
    if isinstance(answer, Mapping):
        return list(answer.get("objects") or []), answer.get("labels"), answer.get("areas")
    return answer, None, None


def _areas_warning(count: int) -> str:
    """What a run says when the model gave areas that could not be used."""
    return (f"{count:,} of the model's areas {'was' if count == 1 else 'were'} dropped, because the model's card "
            "declares no areas output of that name or the map is not a 2-D array of class numbers.")


def detect_region(source, detector, spec: ModelSpec, x: float, y: float, w: float, h: float, frame: int = 0,
                  cancel: Callable[[], bool] | None = None, max_pixels: int = MAX_PIXELS, report: bool = True) -> dict:
    """Run a model on the rectangle (x, y, w, h), in full-resolution image pixels, of one frame.

    Returns {"objects", "counts", "area_mm2", "seconds", "region", "frame", "warnings"}. Each object is
    {"x", "y", "cls", "score"} and maybe "box" and "outline", in image pixels. An outline the model gave that
    cannot be read is left out, its object kept, and a warning says so. area_mm2 is None when the image
    has no known resolution. For a model whose card declares outputs the result also holds "labels", the
    labels it gave by output name (inferra.labels), and "whole", whether the run covered the whole picture; and
    when it gave areas, "areas", each output's map inside the region (inferra.areas.Areas, for the caller to pack).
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
    found, raw_labels, raw_areas = _found(answer)
    kept = [(o, bad) for o, bad in (_clean(item, left, top, sx, sy) for item in found) if x0 <= o["x"] < x1 and y0 <= o["y"] < y1]
    objects = [o for o, _ in kept]
    unread = sum(bad for _, bad in kept)
    warnings = [*spec.notes(), *([_unread_warning(unread)] if unread else [])]
    if unread:
        log.warning("model %s: %s", spec.id, warnings[-1])
    area = (x1 - x0) * source.mpp / 1000 * (y1 - y0) * source.mpp / 1000 if source.mpp else None
    labelled = {}
    if spec.outputs or raw_labels is not None:
        labels, dropped = declared_labels(raw_labels, spec)
        if dropped:
            warnings.append(_dropped_warning(dropped))
            log.warning("model %s: %s", spec.id, warnings[-1])
        if spec.outputs:  # a model without outputs keeps the result it always had
            whole = (x0, y0, x1, y1) == (0, 0, source.width, source.height)
            labelled = {"labels": labels, "whole": whole}
    if raw_areas is not None:
        maps, unused = run_areas(raw_areas, spec, (left, top, left + width, top + height), (x0, y0, x1, y1))
        if unused:
            warnings.append(_areas_warning(unused))
            log.warning("model %s: %s", spec.id, warnings[-1])
        if maps:
            labelled = {**labelled, "areas": maps}
    return {"objects": objects, "counts": count(objects, spec.classes), "area_mm2": area,
            "seconds": round(time.perf_counter() - started, 3), "region": [x0, y0, x1 - x0, y1 - y0], "frame": frame,
            "warnings": warnings, **labelled}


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
            results.append({key: value for key, value in found.items() if key != "areas"})  # a range of frames keeps no maps
        except ValueError:
            if frame >= source.frames:  # this frame was past the real end, and the count is now corrected
                break
            raise
        if progress is not None:
            progress(done + 1, len(frames))
    return {"frames": results, "seconds": round(time.perf_counter() - started, 3)}
