"""A helper for model authors: run a model that takes fixed-size patches over an image of any size.

The image is cut into overlapping patches and the model runs on them in batches. Each object is kept
by exactly one patch, because the image is split at the middle of every overlap, so an object near a
patch border is never counted twice and never lost.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np

# A batch function takes N patches (N x P x P x 3, uint8 RGB) and returns, for each patch, a list of
# objects {"x", "y", "cls", "score"} (and optionally "box") in that patch's pixels.
BatchFn = Callable[[np.ndarray], Sequence[Sequence[dict]]]

PAD_VALUE = 255  # white, so padding beyond the image does not look like content


class Cancelled(Exception):
    """Raised when a run is cancelled between two batches."""


def _origins(length: int, valid: int, stride: int) -> list[int]:
    """Patch origins along one axis so that the valid parts cover [0, length)."""
    origins = [0]
    while origins[-1] + valid < length:
        origins.append(origins[-1] + stride)
    return origins


def _bounds(origins: list[int], valid: int) -> list[tuple[float, float]]:
    """The slice of the axis each patch owns: split at the middle of each overlap."""
    cuts = [(origins[i + 1] + origins[i] + valid) / 2 for i in range(len(origins) - 1)]
    return list(zip([-np.inf, *cuts], [*cuts, np.inf]))


def detect_in_patches(
    image: np.ndarray,
    batch_fn: BatchFn,
    patch: int,
    margin: int = 0,
    overlap: int = 0,
    batch_size: int = 8,
    cancel: Callable[[], bool] | None = None,
) -> list[dict]:
    """Run a patch model over an image of any size and return its objects in image pixels.

    Args:
        image: H x W x 3 uint8 RGB.
        batch_fn: the model, called on batches of patches.
        patch: the patch size the model takes.
        margin: pixels at each patch edge where the model's output is not valid.
        overlap: extra overlap between the valid parts of neighbouring patches.
        batch_size: patches per call to batch_fn.
        cancel: called before each batch; when it returns True, Cancelled is raised. When it also has
            progress(done, total), that is called after each batch, so the page shows how far it is.
    """
    valid = patch - 2 * margin
    stride = valid - overlap
    if valid <= 0 or stride <= 0:
        raise ValueError(f"patch {patch} too small for margin {margin} and overlap {overlap}")
    height, width = image.shape[:2]
    xs, ys = _origins(width, valid, stride), _origins(height, valid, stride)
    widths = ((margin, max(ys[-1] + patch - margin - height, 0)), (margin, max(xs[-1] + patch - margin - width, 0)), (0, 0))
    padded = np.pad(image, widths, mode="constant", constant_values=PAD_VALUE)
    x_bounds, y_bounds = _bounds(xs, valid), _bounds(ys, valid)
    jobs = [(i, j) for j in range(len(ys)) for i in range(len(xs))]
    found_all: list[dict] = []
    for start in range(0, len(jobs), batch_size):
        if cancel is not None and cancel():
            raise Cancelled()
        chunk = jobs[start : start + batch_size]
        batch = np.stack([padded[ys[j] : ys[j] + patch, xs[i] : xs[i] + patch] for i, j in chunk])
        for (i, j), found in zip(chunk, batch_fn(batch)):
            found_all.extend(_keep(found, xs[i] - margin, ys[j] - margin, x_bounds[i], y_bounds[j], width, height))
        report = getattr(cancel, "progress", None)
        if report is not None:
            report(min(start + batch_size, len(jobs)), len(jobs))
    return found_all


def _keep(found, dx, dy, x_bound, y_bound, width, height) -> list[dict]:
    """Shift a patch's objects into image pixels and keep those this patch owns."""
    kept = []
    for item in found:
        x, y = item["x"] + dx, item["y"] + dy
        if x_bound[0] <= x < x_bound[1] and y_bound[0] <= y < y_bound[1] and 0 <= x < width and 0 <= y < height:
            moved = {**item, "x": float(x), "y": float(y)}
            if "box" in item:
                left, top, right, bottom = item["box"]
                moved["box"] = [left + dx, top + dy, right + dx, bottom + dy]
            kept.append(moved)
    return kept
