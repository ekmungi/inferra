"""Tell which format an annotation file, or a folder of them, is in."""

from __future__ import annotations

from pathlib import Path

from inferra.annotation_formats import coco, csv_points, geojson, marks_json, masks
from inferra.annotation_formats.common import AnnotationError, load_json
from inferra.scoring import MARKS_SUFFIX

READABLE = "a .marks.json, CSV, COCO JSON or QuPath GeoJSON file, or a PNG or TIFF instance mask"


def format_of(path: Path) -> str | None:
    """"marks", "csv", "coco", "geojson" or "masks" from a file's name, and for .json from its content.

    None for a file of no such kind. Raises AnnotationError for a .json file that cannot be read.
    """
    suffix = path.suffix.lower()
    if path.name.lower().endswith(MARKS_SUFFIX):
        return "marks"
    if suffix == ".csv":
        return "csv"
    if suffix == ".geojson":
        return "geojson"
    if suffix in masks.SUFFIXES:
        return "masks"
    if suffix == ".json":
        data = load_json(path)
        for kind, module in (("coco", coco), ("geojson", geojson), ("marks", marks_json)):
            if module.looks_like(data):
                return kind
    return None


def _in_folder(path: Path) -> str | None:
    """A file's format as one of many in a folder, where unrelated files are expected."""
    try:
        kind = format_of(path)
    except AnnotationError:
        return None
    if kind == "csv" and not csv_points.has_points(path):
        return None
    return kind


def folder_files(folder: Path, pictures: set[Path]) -> tuple[str, list[Path], list[Path]]:
    """(format, the files to read, the files left alone) for a folder of annotation files.

    pictures are the resolved paths of the project's own pictures, which are never read as masks.
    Annotation text files come before pictures, so marks beside pictures are read as marks.
    Raises AnnotationError when the folder holds no annotation files, or more than one kind.
    """
    try:
        files = sorted(p for p in folder.iterdir()
                       if p.is_file() and not p.name.startswith(".") and p.resolve() not in pictures)
    except OSError as error:
        raise AnnotationError(f"{folder.name}: the folder cannot be read: {error.strerror or error}") from None
    kinds = {path: _in_folder(path) for path in files}
    text = sorted({kind for kind in kinds.values() if kind and kind != "masks"})
    if len(text) > 1:
        raise AnnotationError(f"{folder.name}: holds more than one kind of annotation file ({', '.join(text)}); "
                              "pick one file, or a folder with one kind")
    chosen = text[0] if text else "masks" if "masks" in kinds.values() else None
    if chosen is None:
        raise AnnotationError(f"{folder.name}: no annotation files here; pick the folder that holds them, with "
                              f"each file being {READABLE}")
    return (chosen, [p for p in files if kinds[p] == chosen], [p for p in files if kinds[p] != chosen])


def detect_format(path: Path) -> str:
    """The format of an annotation file or folder: "marks", "csv", "coco", "geojson" or "masks"."""
    path = Path(path)
    if path.is_dir():
        return folder_files(path, set())[0]
    if not path.is_file():
        raise AnnotationError(f"there is no file or folder at {path}")
    kind = format_of(path)
    if kind is None:
        raise AnnotationError(f"{path.name}: not an annotation file Inferra reads; it needs {READABLE}")
    return kind
