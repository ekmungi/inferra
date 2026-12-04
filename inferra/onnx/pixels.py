"""How the built-in ONNX runner turns a picture into the network's input, and network pixels back into the picture's.

A coordinate here is a pixel's centre counted from the top-left pixel's centre, as in the objects that
models return, so the pixel in column 3 has x = 3 and its left edge is at x = 2.5.
"""

from __future__ import annotations

import numpy as np

WHITE, BLACK = 255, 0


def _bins(length: int, out: int) -> tuple[np.ndarray, np.ndarray]:
    """Where each output pixel's input pixels start and end along one side (the bins of adaptive average pooling)."""
    index = np.arange(out)
    return (index * length) // out, ((index + 1) * length + out - 1) // out


def _bin_sums(values: np.ndarray, out: int, axis: int) -> tuple[np.ndarray, np.ndarray]:
    """The sum of each bin's pixels along one axis, and how many pixels each bin holds."""
    starts, ends = _bins(values.shape[axis], out)
    totals = np.cumsum(values, axis=axis)
    totals = np.concatenate([np.zeros_like(np.take(totals, [0], axis=axis)), totals], axis=axis)
    return np.take(totals, ends, axis=axis) - np.take(totals, starts, axis=axis), ends - starts


def resize_area(image: np.ndarray, scale: float) -> np.ndarray:
    """The uint8 picture resized by scale, each output pixel the average of the input pixels it covers.

    The output has round(side x scale) pixels per side, at least one. This is PyTorch's "area" resize,
    which training code most often uses to shrink pictures; the averages are rounded half to even, as
    PyTorch rounds them. The input is not changed.
    """
    if scale == 1.0:
        return np.array(image, dtype=np.uint8, copy=True)
    height, width = image.shape[:2]
    out_h, out_w = max(1, round(height * scale)), max(1, round(width * scale))
    # Sums of whole numbers are exact, so dividing once gives exactly the averages PyTorch rounds
    rows, row_counts = _bin_sums(image.astype(np.int64), out_h, axis=0)
    sums, col_counts = _bin_sums(rows, out_w, axis=1)
    averages = sums / (row_counts[:, None] * col_counts[None, :])[..., None]
    return np.clip(np.round(averages), 0, 255).astype(np.uint8)


def pad(image: np.ndarray, bottom: int, right: int, mode: str) -> np.ndarray:
    """The picture with rows added below and columns to the right: reflected, the edge repeated, black or white."""
    if bottom == 0 and right == 0:
        return image
    widths = ((0, bottom), (0, right), (0, 0))
    if mode in ("black", "white"):
        return np.pad(image, widths, mode="constant", constant_values=WHITE if mode == "white" else BLACK)
    return np.pad(image, widths, mode="reflect" if mode == "reflect" else "edge")


def to_input(image: np.ndarray, settings) -> np.ndarray:
    """The network's input (1, 3, H, W) as float32 from a uint8 RGB picture: colour order, value range, mean and std."""
    pixels = image[..., ::-1] if settings.channels == "bgr" else image
    values = pixels.astype(np.float32)
    if settings.pixels == "0-1":
        values = values / np.float32(255.0)
    values = (values - np.asarray(settings.mean, np.float32)) / np.asarray(settings.std, np.float32)
    return np.ascontiguousarray(values.transpose(2, 0, 1)[None])


def to_picture(value: float, ratio: float) -> float:
    """A coordinate in network pixels as a coordinate in the picture's pixels; ratio is picture pixels per network pixel.

    Pixel centres line up, as they do after an area resize: network pixel 0 covers picture pixels 0 and 1
    at half size, so its centre is at 0.5.
    """
    return (value + 0.5) * ratio - 0.5
