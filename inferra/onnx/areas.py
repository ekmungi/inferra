"""Object sizes for the built-in ONNX runner: each peak's share of an area map, and the box of a circle.

A centre-point model often gives, beside its map of object centres, a map of the pixels that objects
cover. A covered pixel belongs to its nearest peak when that peak lies in the same connected piece of
the area map, so touching objects share their piece; a peak outside every piece keeps its own pixel.
An object's size is then a circle with the area of its pixels, which is how such counters give a size.
"""

from __future__ import annotations

import math

import cv2
import numpy as np


def peak_areas(area: np.ndarray, peaks: list[tuple[float, float, float]], threshold: float) -> np.ndarray:
    """The number of area-map pixels that belong to each peak, in the order of peaks.

    area holds the area map's values (H, W), and a pixel above the threshold is covered; peaks are
    (x, y, score) at whole network pixels, as find_centres gives them.
    """
    if not peaks:
        return np.zeros(0, dtype=np.int64)
    # Imported here, so Inferra starts without the runner's libraries; it gives the exact nearest peak of every pixel
    from scipy import ndimage

    xs = np.array([int(x) for x, _, _ in peaks])
    ys = np.array([int(y) for _, y, _ in peaks])
    _, pieces = cv2.connectedComponents((area > threshold).astype(np.uint8), connectivity=4)
    not_peak = np.ones(area.shape, dtype=bool)
    not_peak[ys, xs] = False
    # Only the nearest peak's position is needed, so the distances themselves are not kept (they would double the memory)
    near_y, near_x = ndimage.distance_transform_edt(not_peak, return_distances=False, return_indices=True)
    peak_index = np.full(area.shape, -1, dtype=np.int64)
    peak_index[ys, xs] = np.arange(len(peaks))
    nearest = peak_index[near_y, near_x]
    peak_piece = pieces[ys, xs]  # 0 for a peak outside every piece
    owned = (pieces > 0) & (peak_piece[nearest] == pieces)
    return np.bincount(nearest[owned], minlength=len(peaks)) + (peak_piece == 0)


def circle_box(x: float, y: float, area: float, ratio_x: float, ratio_y: float) -> list[float]:
    """[left, top, right, bottom] around a circle of `area` network pixels centred at x, y in the picture.

    ratio_x and ratio_y are picture pixels per network pixel, so the radius follows each side's scale.
    """
    radius = math.sqrt(max(area, 1.0) / math.pi)
    return [x - radius * ratio_x, y - radius * ratio_y, x + radius * ratio_x, y + radius * ratio_y]
