"""Read instance masks: pictures where 0 is background and each object has its own whole number."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from PIL import Image

from inferra.annotation_formats.common import DEFAULT_CLASS, AnnotationError, Entry, Reading, mark

SUFFIXES = {".png", ".tif", ".tiff"}  # lossless formats only: JPEG changes the numbers
FOLDER_ENDING = re.compile(r"[_-]masks$", re.IGNORECASE)
CORNERS_TOUCH = np.ones((3, 3), dtype=int)  # pixels that touch at a corner are one object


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


def _centres(pixels: np.ndarray) -> list[tuple[float, float]]:
    """Each label's centroid. A pixel's middle is half a pixel in from its top-left corner."""
    ys, xs = np.nonzero(pixels)
    _, owner = np.unique(pixels[ys, xs], return_inverse=True)  # labels may be sparse or very large
    counts = np.bincount(owner)
    across = np.bincount(owner, weights=xs) / counts + 0.5
    down = np.bincount(owner, weights=ys) / counts + 0.5
    return list(zip(across.tolist(), down.tolist()))


def read(path: Path, cls: str | None) -> Reading:
    """One picture's mask, one mark per object. cls replaces the class taken from the folder's name."""
    pixels = _labels(path)
    name = cls or folder_class(path.resolve().parent)
    warnings = [] if cls else [f"the class '{name}' comes from the mask folder's name"]
    foreground = pixels[pixels != 0]
    if foreground.size and foreground.min() == foreground.max():
        pixels = _pieces(path, pixels)
        warnings.append("masks with one value besides 0 were split into connected pieces, one mark per piece")
    marks = tuple(mark(x, y, name) for x, y in _centres(pixels))
    size = (pixels.shape[1], pixels.shape[0])
    entry = Entry(path.stem, marks, path, size=size, strict_size=True)
    return Reading((entry,), tuple(warnings))
