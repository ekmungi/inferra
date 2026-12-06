"""COCO run-length masks: reading the run lengths, written as a list or as the compressed string pycocotools writes,
and decoding the part of the mask that holds the object.

A run-length mask is {"size": [height, width], "counts": ...}. The runs go down the columns, from the top-left
pixel, and alternate between background and object, starting with background.
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np

OFFSET = 48  # the compressed form writes each 5-bit piece of a number as a character from "0"
MAX_PIECES = 13  # 5-bit pieces in one compressed number; 13 hold 64 bits, more than any picture needs
MAX_SIDE = 1_000_000  # pixels: a mask side beyond any picture
MAX_WINDOW = 100_000_000  # pixels decoded for one object (100 MB); a mask spread wider is refused, not decoded


class OverBudget(ValueError):
    """A mask that could be decoded, but would decode more pixels than the caller has left to spend."""


def counts_from_string(text: str) -> list[int]:
    """Run lengths from a compressed COCO string: 5 bits per character, offset by 48, with a continuation bit.

    From the fourth run on, the string holds the difference to the run two places back. Raises ValueError for a
    character that is not part of a number, or a string that ends in the middle of one.
    """
    counts, p = [], 0
    while p < len(text):
        x, k, more = 0, 0, True
        while more:
            if p >= len(text) or k >= MAX_PIECES:
                raise ValueError("the compressed run lengths end in the middle of a number")
            c = ord(text[p]) - OFFSET
            if not 0 <= c < 64:
                raise ValueError("the compressed run lengths hold a character that is not part of a number")
            x |= (c & 0x1F) << (5 * k)
            more = bool(c & 0x20)
            p += 1
            k += 1
            if not more and c & 0x10:
                x |= -1 << (5 * k)  # a negative difference
        if len(counts) > 2:
            x += counts[-2]
        counts.append(x)
    return counts


def _whole(value: object) -> int:
    """A run length written as a whole number (5 or 5.0). Raises ValueError for text, true, false and fractions."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("a run length is not a number")
    if isinstance(value, float) and not value.is_integer():
        raise ValueError("a run length is not a whole number")
    return int(value)


def _size(raw: object) -> tuple[int, int]:
    """The (height, width) a mask states. Raises ValueError unless both are whole numbers above 0 within any picture."""
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise ValueError("the mask does not state its height and width")
    height, width = (_whole(v) for v in raw)
    if not (0 < height <= MAX_SIDE and 0 < width <= MAX_SIDE):
        raise ValueError("the mask's height and width are not sizes of a picture")
    return height, width


def _runs(segmentation: object) -> tuple[int, int, np.ndarray]:
    """The (height, width) and run lengths of a mask, checked to fill it exactly. Raises ValueError otherwise."""
    if not isinstance(segmentation, Mapping):
        raise ValueError("a run-length mask is a JSON object with a size and counts")
    height, width = _size(segmentation.get("size"))
    counts = segmentation.get("counts")
    if isinstance(counts, str):
        runs = counts_from_string(counts)
    elif isinstance(counts, list):
        runs = [_whole(c) for c in counts]
    else:
        raise ValueError("the mask's counts are neither a list nor a compressed string")
    if any(r < 0 for r in runs) or sum(runs) != height * width:
        raise ValueError("the run lengths do not fill the mask")
    return height, width, np.asarray(runs, dtype=np.int64)


def decode_rle(segmentation: object, allowance: int = MAX_WINDOW) -> tuple[np.ndarray, int, int]:
    """The smallest part of a run-length mask that holds every object pixel, as a boolean (rows, columns) array,
    with the column and row of its top-left pixel in the whole mask.

    Only the columns the object spans are decoded, so a small object on a large picture stays quick; those
    columns' pixels, height times columns spanned, are what decoding costs. Raises ValueError for a mask that
    cannot be read, one with no object pixel, and one whose object spans more than MAX_WINDOW pixels of columns,
    and OverBudget, a ValueError, for one that spans more than allowance pixels.
    """
    height, _, runs = _runs(segmentation)
    ends = np.cumsum(runs)
    starts = ends - runs
    filled = np.arange(len(runs)) % 2 == 1  # every second run is the object's
    present = filled & (runs > 0)
    if not present.any():
        raise ValueError("the mask holds no pixel of the object")
    left, right = int(starts[present].min()) // height, int(ends[present].max() - 1) // height
    low, high = left * height, (right + 1) * height
    if high - low > MAX_WINDOW:
        raise ValueError("the mask's object is spread over too many pixels to decode")
    if high - low > allowance:
        raise OverBudget("the file's masks together are too large to decode")
    lengths = np.clip(ends, low, high) - np.clip(starts, low, high)  # each run's part inside those columns
    columns = np.repeat(filled, lengths).reshape((height, right - left + 1), order="F")
    rows = np.flatnonzero(columns.any(axis=1))
    return columns[rows[0]: rows[-1] + 1], left, int(rows[0])
