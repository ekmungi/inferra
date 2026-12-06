"""Read instance masks: pictures where 0 is background and each object has its own whole number. Each object keeps
the box of its pixels and the traced outline of its largest piece."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from PIL import Image

from inferra.annotation_formats.common import DEFAULT_CLASS, AnnotationError, Entry, Reading, mark, with_shapes
from inferra.outlines import made_outline, trace

SUFFIXES = {".png", ".tif", ".tiff"}  # lossless formats only: JPEG changes the numbers
FOLDER_ENDING = re.compile(r"[_-]masks$", re.IGNORECASE)
CORNERS_TOUCH = np.ones((3, 3), dtype=int)  # pixels that touch at a corner are one object
PIXEL_MIDDLE = 0.5  # a pixel's middle lies half a pixel in from its top-left corner
TRACE_BUDGET = 8  # box pixels traced per mask pixel at most; labels scattered over the picture would cost far more


def folder_class(folder: Path) -> str:
    """The class a mask folder's name gives: plaque_masks gives plaque."""
    return FOLDER_ENDING.sub("", folder.name) or DEFAULT_CLASS


def _labels(path: Path) -> np.ndarray:
    """The mask's numbers as an array. Raises AnnotationError for a picture that is not a label picture."""
    try:
        with Image.open(path) as image:
            if getattr(image, "n_frames", 1) > 1:
                raise AnnotationError(f"{path.name}: has several pages; export one label picture per picture")
            if len(image.getbands()) != 1:
                raise AnnotationError(f"{path.name}: has colour or transparency channels; a label picture holds "
                                      "one number per pixel (0 for background)")
            pixels = np.asarray(image)
    except Image.DecompressionBombError:
        raise AnnotationError(f"{path.name}: the mask is too large to read") from None
    except AnnotationError:
        raise
    except (OSError, SyntaxError, ValueError) as error:  # Pillow raises each of these for a broken file
        raise AnnotationError(f"{path.name}: cannot be read as a picture: {error}") from None
    if pixels.dtype.kind == "f" and not np.array_equal(pixels, np.floor(pixels)):
        raise AnnotationError(f"{path.name}: holds fractions, so it looks like a probability map, not a label picture")
    if pixels.dtype.kind in "fi" and pixels.size and pixels.min() < 0:
        raise AnnotationError(f"{path.name}: holds negative numbers; background is 0 and objects count from 1")
    return pixels


def _pieces(path: Path, pixels: np.ndarray) -> np.ndarray:
    """Number the connected pieces of a mask that marks every object with the same value."""
    try:
        from scipy import ndimage  # optional: it comes with the model libraries
    except ImportError:
        raise AnnotationError(f"{path.name}: every object has the same value, and telling them apart needs scipy; "
                              "install it with `uv sync --extra models`, or export a mask that numbers the "
                              "objects") from None
    pieces, _ = ndimage.label(pixels != 0, structure=CORNERS_TOUCH)
    return pieces


def _extent(owner: np.ndarray, at: np.ndarray, number: int) -> tuple[np.ndarray, np.ndarray]:
    """The first and last pixel index along one axis of each of number labels, from the label of every pixel."""
    first = np.full(number, np.iinfo(np.int64).max, dtype=np.int64)
    last = np.full(number, -1, dtype=np.int64)
    np.minimum.at(first, owner, at)
    np.maximum.at(last, owner, at)
    return first, last


def _objects(pixels: np.ndarray, name: str) -> tuple[tuple[dict, ...], bool]:
    """One object per label at the centroid of its pixels, and whether their shapes were kept.

    Each object keeps the box that holds its pixels and the outline of its largest piece, traced through the
    middles of its edge pixels (none for a piece too thin to enclose anything). Tracing looks at each label's box,
    so when the boxes together hold more than TRACE_BUDGET times the mask's pixels, as when labels are scattered
    over the whole picture, every object stays a point at its centre, as all of them were before shapes were read.
    """
    ys, xs = np.nonzero(pixels)
    labels, owner = np.unique(pixels[ys, xs], return_inverse=True)  # labels may be sparse or very large
    counts = np.bincount(owner)
    across = (np.bincount(owner, weights=xs) / counts + PIXEL_MIDDLE).tolist()
    down = (np.bincount(owner, weights=ys) / counts + PIXEL_MIDDLE).tolist()
    (left, right), (top, bottom) = _extent(owner, xs, len(labels)), _extent(owner, ys, len(labels))
    if int(((right - left + 1) * (bottom - top + 1)).sum()) > TRACE_BUDGET * pixels.size:
        return tuple(mark(x, y, name) for x, y in zip(across, down)), False
    found = []
    for i, label in enumerate(labels):
        traced = trace(pixels[top[i]:bottom[i] + 1, left[i]:right[i] + 1] == label)  # only the box is looked at
        outline = None if traced is None else made_outline(traced + (left[i] + PIXEL_MIDDLE, top[i] + PIXEL_MIDDLE))
        box = [left[i], top[i], right[i] + 1, bottom[i] + 1]
        found.append(with_shapes(mark(across[i], down[i], name), box, outline)[0])
    return tuple(found), True


def read(path: Path, cls: str | None) -> Reading:
    """One picture's mask, one object per label, each with its box and outline. cls replaces the class taken from
    the folder's name."""
    pixels = _labels(path)
    name = cls or folder_class(path.resolve().parent)
    warnings = [] if cls else [f"the class '{name}' comes from the mask folder's name"]
    foreground = pixels[pixels != 0]
    if foreground.size and foreground.min() == foreground.max():
        pixels = _pieces(path, pixels)
        warnings.append("masks with one value besides 0 were split into connected pieces, one mark per piece")
    marks, shaped = _objects(pixels, name)
    if not shaped:
        warnings.append(f"{path.name}: its objects are spread over too much of the picture to trace their outlines "
                        "in good time, so they are kept as points")
    size = (pixels.shape[1], pixels.shape[0])
    entry = Entry(path.stem, marks, path, size=size, strict_size=True)
    return Reading((entry,), tuple(warnings))
