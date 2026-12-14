"""Areas: a class for each pixel of a picture, such as tumour and stroma, kept as a picture file of class numbers.

An output of the kind "areas" (inferra.outputs) lists its classes; class number 1 is the first of them, and 0 is
no class. A set's marks file names the picture's areas file, which lies beside it, and how many picture pixels
one of its pixels covers, so that a slide's areas stay small:

    "areas": {"tissue": {"file": "slide-01.tissue.areas.png", "scale": 16}}

The file is an 8-bit grey PNG whose pixel values are the class numbers. A map is compared with another by
sampling both on one grid over the region, as fine as the finer of the two maps, and counting, for each class by
its name, the points where they agree: the Dice score is twice the shared points over the points of both, and the
overlap the shared points over the points of either. Up to GRID_SIDE points a side that is every pixel of the
finer map, so the counts are areas; a finer map is sampled at every n-th pixel.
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

from inferra.json_files import positive_number
from inferra.outputs import NAME_MAX, OUTPUTS_MAX

log = logging.getLogger(__name__)

SIDE_MAX = 16_384  # pixels along a side of an areas file; a larger one is refused before it is decoded
PIXELS_MAX = 100_000_000  # pixels of an areas file in all, 100 MB in memory; below what Pillow itself refuses
SHOWN_SIDE = 2048  # pixels along the longer side of the map sent to the page, which stretches it over the picture
GRID_SIDE = 2048  # points along a side of the grid two maps are compared on
KEPT = 8  # maps kept in memory between requests, at most
KEPT_BYTES = 256_000_000  # and at most this much of them together; the newest is always kept
PNG_GREY, PNG_PALETTE = 0, 3  # the colour types of a PNG header that hold one number for each pixel
_PLAIN = set("/\\:")  # what an areas file's name may not hold: it lies beside its marks file, nowhere else

Rectangle = tuple[float, float, float, float]  # (x0, y0, x1, y1) in picture pixels


@dataclass(frozen=True)
class Areas:
    """A map of class numbers, the rectangle of the picture it covers, and the classes its numbers stand for.
    named is False when nobody declared the classes and they are only "class 1", "class 2" and so on."""

    array: np.ndarray
    extent: Rectangle
    classes: tuple[str, ...]
    named: bool = True


def _scale(value: object) -> float | None:
    """A scale above 0, 1 when none is given, or None for anything else."""
    if value is None:
        return 1.0
    return positive_number(value)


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


def _size(path: Path, palette: bool = True) -> tuple[int, int]:
    """A map file's (width, height) from its header. palette lets a picture with a colour palette through: its indexes
    are class numbers, and they are no strengths. Raises ValueError when it is no 8-bit grey PNG of an allowed size."""
    try:
        with Path(path).open("rb") as file:
            head = file.read(26)  # the signature and the header: its bit depth and colour type are bytes 24 and 25
        with Image.open(path) as picture:
            kind, size = picture.format, picture.size
    except Exception as error:  # Pillow raises errors of many kinds for a damaged file; none may stop a request
        raise ValueError(f"the map file {path.name} cannot be read: {error}") from None
    depth, colour = (head[24], head[25]) if len(head) == 26 else (0, -1)
    # A grey picture of fewer bits would be stretched to 0 to 255 when it is read, and its numbers changed
    if kind != "PNG" or not ((colour == PNG_GREY and depth == 8) or (palette and colour == PNG_PALETTE)):
        raise ValueError(f"the map file {path.name} is not an 8-bit grey PNG, whose pixel values are a map's numbers")
    if max(size) > SIDE_MAX or size[0] * size[1] > PIXELS_MAX:
        raise ValueError(f"the map file {path.name} is {size[0]} x {size[1]} pixels, larger than {SIDE_MAX} a side "
                         f"or {PIXELS_MAX:,} pixels in all; save it at a coarser scale")
    return size


def load_map(path: Path, palette: bool = True) -> np.ndarray:
    """An areas file as an array of class numbers (height, width), or a heat map's file as its strengths, read again
    only when the file changed; palette as _size says. Raises ValueError when it cannot be read as one."""
    path = Path(path)
    try:
        stat = path.stat()
    except OSError as error:
        raise ValueError(f"the map file {path.name} cannot be read: {error}") from None
    key = (str(path), stat.st_mtime_ns, stat.st_size, palette)
    with _lock:
        if key in _maps:
            _maps.move_to_end(key)
            return _maps[key]
    _size(path, palette)
    try:
        with Image.open(path) as picture:
            array = np.array(picture, dtype=np.uint8)  # a palette picture gives its indexes, which are the numbers
    except Exception as error:  # a file damaged past its header fails here, with an error of any kind
        raise ValueError(f"the map file {path.name} cannot be read: {error}") from None
    if array.ndim != 2:
        raise ValueError(f"the map file {path.name} is not an 8-bit grey PNG, whose pixel values are a map's numbers")
    array.setflags(write=False)
    with _lock:
        _maps[key] = array
        while len(_maps) > 1 and (len(_maps) > KEPT or sum(held.nbytes for held in _maps.values()) > KEPT_BYTES):
            _maps.popitem(last=False)
    return array


def describe(path: Path, scale: float, palette: bool = True) -> dict | None:
    """What the page needs of a map file to stretch it over the picture: its scale, the picture pixels it covers, and
    a text that changes with the file, {"scale", "extent": [width, height], "version"}; None when the file cannot be
    used. palette is as _size says."""
    try:
        width, height = _size(Path(path), palette)
        stat = Path(path).stat()
    except (ValueError, OSError) as error:
        log.warning("%s", error)
        return None
    return {"scale": scale, "extent": [width * scale, height * scale], "version": f"{stat.st_mtime_ns:x}-{stat.st_size:x}"}


def described_maps(marks_file: Path, named: Mapping[str, Mapping], palette: bool = True) -> dict:
    """What the page needs of each map file, areas or heat, that a set's document names for a picture, by output
    name; the files lie beside the picture's marks file, and one that cannot be used is left out."""
    found = {name: describe(Path(marks_file).parent / entry["file"], entry["scale"], palette)
             for name, entry in named.items()}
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


def compare(reference: np.ndarray, reference_classes: Sequence[str], answer: np.ndarray,
            answer_classes: Sequence[str]) -> dict:
    """Two maps of one shape compared class by class, the classes matched by their names.

    Returns {"rows", "mean_dice"}: one row {"name", "reference", "answer", "dice", "iou"} for each class that
    occurs on either side, the reference's classes first; reference and answer are the class's share of the
    points. A class on one side only scores 0; a class on neither has no row, because agreeing on its absence
    says nothing about how well it is found. mean_dice is the mean over the rows, None without any.
    """
    rows, points = [], reference.size
    # One pass counts every pair of numbers; each class is then read from the table, however many there are
    pairs = np.bincount(reference.ravel().astype(np.int64) * 256 + answer.ravel(), minlength=65536).reshape(256, 256)
    for name in dict.fromkeys([*reference_classes, *answer_classes]):
        r = reference_classes.index(name) + 1 if name in reference_classes else None
        a = answer_classes.index(name) + 1 if name in answer_classes else None
        marked = int(pairs[r].sum()) if r is not None and r < 256 else 0
        answered = int(pairs[:, a].sum()) if a is not None and a < 256 else 0
        if not marked and not answered:
            continue
        shared = int(pairs[r, a]) if marked and answered else 0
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
