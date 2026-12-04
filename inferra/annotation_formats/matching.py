"""Find the picture an annotation entry means, by file name, whatever its capitals or extension."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

import openslide
from PIL import Image

from inferra.media import SUFFIXES, kind_of


def _whole(name: str) -> str:
    """The name with any folders, in lower case, with one kind of slash."""
    return name.replace("\\", "/").casefold()


def _base(name: str) -> str:
    """The file name without its folders, in lower case; either kind of slash separates folders."""
    return re.split(r"[\\/]", name)[-1].casefold()


def _stem(name: str) -> str:
    """The file name without folders or a media extension; a dot that is not an extension stays."""
    base = _base(name)
    suffix = Path(base).suffix
    return base[: -len(suffix)] if suffix in SUFFIXES else base


class PictureIndex:
    """The pictures that can take marks, looked up by name. Videos are left out: they carry no marks."""

    def __init__(self, pictures: Mapping[str, Path]) -> None:
        """pictures maps each picture's file name to its path."""
        self.names = [name for name, path in pictures.items() if kind_of(Path(path)) != "video"]

    def find(self, wanted: str) -> list[str]:
        """The pictures a name could mean.

        Tried in turn: the same name with its folders, the same file name, the same stem.
        """
        for form in (_whole, _base, _stem):
            found = [name for name in self.names if form(name) == form(wanted)]
            if found:
                return found
        return []


def picture_size(path: Path) -> tuple[int, int] | None:
    """A picture's or slide's (width, height) from its header, or None when it cannot be told."""
    try:
        with openslide.open_slide(str(path)) as slide:
            return slide.dimensions
    except (openslide.OpenSlideError, OSError, ValueError, Image.DecompressionBombError):
        return None
