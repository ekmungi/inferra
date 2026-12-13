"""Areas: a class for each pixel of a picture, such as tumour and stroma, kept as a picture file of class numbers.

An output of the kind "areas" (inferra.outputs) lists its classes; class number 1 is the first of them, and 0 is
no class. A set's marks file names the picture's areas file, which lies beside it, and how many picture pixels
one of its pixels covers, so that a slide's areas stay small:

    "areas": {"tissue": {"file": "slide-01.tissue.areas.png", "scale": 16}}

The file is an 8-bit grey PNG whose pixel values are the class numbers. A map is compared with another by
sampling both on one grid over the region and counting, for each class by its name, the points where they agree:
the Dice score is twice the shared points over the points of both, and the overlap the shared points over the
points of either.
"""

from __future__ import annotations

import io
import logging
import math
import threading
from collections import OrderedDict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from inferra.outputs import NAME_MAX, OUTPUTS_MAX

log = logging.getLogger(__name__)

SIDE_MAX = 16_384  # pixels along a side of an areas file; a larger one is refused before it is decoded
SHOWN_SIDE = 2048  # pixels along the longer side of the map sent to the page, which stretches it over the picture
GRID_SIDE = 2048  # points along a side of the grid two maps are compared on
KEPT = 8  # maps kept in memory between requests
_PLAIN = set("/\\:")  # what an areas file's name may not hold: it lies beside its marks file, nowhere else

Rectangle = tuple[float, float, float, float]  # (x0, y0, x1, y1) in picture pixels


@dataclass(frozen=True)
class Areas:
    """A map of class numbers, the rectangle of the picture it covers, and the classes its numbers stand for."""

    array: np.ndarray
    extent: Rectangle
    classes: tuple[str, ...]


def _scale(value: object) -> float | None:
    """A scale above 0, 1 when none is given, or None for anything else."""
    if value is None:
        return 1.0
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        return None
    return float(value)


def clean_areas(raw: object) -> tuple[dict[str, dict], int]:
    """The areas a marks file names, {output name: {"file", "scale"}}, and how many entries could not be read.

    A file is a PNG file's plain name, without a folder. None gives none and no fault. At most OUTPUTS_MAX are
    read, and each one beyond them counts as unread.
    """
    if raw is None:
        return {}, 0
    if not isinstance(raw, Mapping):
        return {}, 1
    found, unread = {}, max(0, len(raw) - OUTPUTS_MAX)
    for name, entry in list(raw.items())[:OUTPUTS_MAX]:
        file = entry.get("file") if isinstance(entry, Mapping) else None
        scale = _scale(entry.get("scale")) if isinstance(entry, Mapping) else None
        plain = (isinstance(file, str) and file.lower().endswith(".png") and not file.startswith(".")
                 and not _PLAIN & set(file))
        if not isinstance(name, str) or not name or not plain or scale is None:
            unread += 1
        else:
            found[name[:NAME_MAX]] = {"file": file, "scale": scale}
    return found, unread


_maps: OrderedDict[tuple, np.ndarray] = OrderedDict()
_lock = threading.Lock()


def _size(path: Path) -> tuple[int, int]:
    """An areas file's (width, height) from its header. Raises ValueError when it is no 8-bit grey PNG of an
    allowed size."""
    try:
        with Image.open(path) as picture:
            kind, mode, size = picture.format, picture.mode, picture.size
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise ValueError(f"the areas file {path.name} cannot be read: {error}") from None
    if kind != "PNG" or mode not in ("L", "P"):
        raise ValueError(f"the areas file {path.name} is not an 8-bit grey PNG whose pixel values are class numbers")
    if max(size) > SIDE_MAX:
        raise ValueError(f"the areas file {path.name} is {size[0]} x {size[1]} pixels, larger than {SIDE_MAX} a side; "
                         "save it at a coarser scale")
    return size


def load_map(path: Path) -> np.ndarray:
    """An areas file as an array of class numbers (height, width), read again only when the file changed.
    Raises ValueError when it cannot be read as one."""
    path = Path(path)
    try:
        stat = path.stat()
    except OSError as error:
        raise ValueError(f"the areas file {path.name} cannot be read: {error}") from None
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    with _lock:
        if key in _maps:
            _maps.move_to_end(key)
            return _maps[key]
    _size(path)
    try:
        with Image.open(path) as picture:
            array = np.array(picture, dtype=np.uint8)  # a palette picture gives its indexes, which are the numbers
    except (OSError, ValueError) as error:
        raise ValueError(f"the areas file {path.name} cannot be read: {error}") from None
    array.setflags(write=False)
    with _lock:
        _maps[key] = array
        while len(_maps) > KEPT:
            _maps.popitem(last=False)
    return array


def describe(path: Path, scale: float) -> dict | None:
    """What the page needs of an areas file to stretch it over the picture: its scale and the picture pixels it
    covers, {"scale", "extent": [width, height]}; None when the file cannot be used."""
    try:
        width, height = _size(Path(path))
    except ValueError as error:
        log.warning("%s", error)
        return None
    return {"scale": scale, "extent": [width * scale, height * scale]}


def described_areas(marks_file: Path, document: Mapping) -> dict:
    """What the page needs of each areas file a set's document names for a picture, by output name; the files
    lie beside the picture's marks file, and one that cannot be used is left out."""
    found = {name: describe(Path(marks_file).parent / named["file"], named["scale"])
             for name, named in document["areas"].items()}
    return {name: described for name, described in found.items() if described is not None}


def grid_shape(region: Rectangle, cell: float, side: int = GRID_SIDE) -> tuple[int, int]:
    """The (rows, columns) of a grid over a region with one point for each cell picture pixels, at most side."""
    width, height = region[2] - region[0], region[3] - region[1]
    return (max(1, min(side, math.ceil(height / cell))), max(1, min(side, math.ceil(width / cell))))


def sample(found: Areas, region: Rectangle, shape: tuple[int, int]) -> np.ndarray:
    """The class numbers of a map at the points of a grid of shape (rows, columns) over a region: each point is
    the middle of its cell, and a point outside the map has no class."""
    rows, columns = shape
    x0, y0, x1, y1 = found.extent
    height, width = found.array.shape[:2]
    xs = region[0] + (np.arange(columns) + 0.5) * (region[2] - region[0]) / columns
    ys = region[1] + (np.arange(rows) + 0.5) * (region[3] - region[1]) / rows
    cols = np.floor((xs - x0) / (x1 - x0) * width).astype(np.int64)
    lines = np.floor((ys - y0) / (y1 - y0) * height).astype(np.int64)
    inside = ((lines >= 0) & (lines < height))[:, None] & ((cols >= 0) & (cols < width))[None, :]
    taken = found.array[np.clip(lines, 0, height - 1)[:, None], np.clip(cols, 0, width - 1)[None, :]]
    return np.where(inside, taken, 0).astype(np.uint8)


def _named(array: np.ndarray, classes: Sequence[str], name: str) -> np.ndarray:
    """Where a map holds the class called name; nowhere when its classes do not list it."""
    return array == classes.index(name) + 1 if name in classes else np.zeros(array.shape, dtype=bool)


def compare(reference: np.ndarray, reference_classes: Sequence[str], answer: np.ndarray,
            answer_classes: Sequence[str]) -> dict:
    """Two maps of one shape compared class by class, the classes matched by their names.

    Returns {"rows", "mean_dice"}: one row {"name", "reference", "answer", "dice", "iou"} for each class that
    occurs on either side, the reference's classes first; reference and answer are the class's share of the
    points. A class on one side only scores 0; a class on neither has no row, because agreeing on its absence
    says nothing about how well it is found. mean_dice is the mean over the rows, None without any.
    """
    rows, points = [], reference.size
    for name in dict.fromkeys([*reference_classes, *answer_classes]):
        truth, found = _named(reference, reference_classes, name), _named(answer, answer_classes, name)
        marked, answered = int(np.count_nonzero(truth)), int(np.count_nonzero(found))
        if not marked and not answered:
            continue
        shared = int(np.count_nonzero(truth & found))
        rows.append({"name": name, "reference": marked / points, "answer": answered / points,
                     "dice": 2 * shared / (marked + answered), "iou": shared / (marked + answered - shared)})
    return {"rows": rows, "mean_dice": sum(row["dice"] for row in rows) / len(rows) if rows else None}


def shown_png(array: np.ndarray, side: int = SHOWN_SIDE) -> bytes:
    """A map as the page gets it: an 8-bit grey PNG of the class numbers, at most side pixels along its longer
    side (every n-th pixel of a larger one, never a mixture of classes), without any metadata."""
    step = max(1, math.ceil(max(array.shape[:2]) / side))
    out = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(array[::step, ::step], dtype=np.uint8), "L").save(out, "PNG")
    return out.getvalue()
