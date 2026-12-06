"""Turn other tools' annotation files into Inferra's marks: one object per annotated object, at its centre, with
the box and the outline the file gives it (see inferra.objects).

Reads Inferra's own .marks.json files, CSV files of points, COCO JSON, QuPath GeoJSON and instance
mask pictures (the readers are in inferra.annotation_formats). Nothing is written while reading:
read_annotations says what it found, and write_marks saves one picture's marks when the caller asks.
x and y are full-resolution pixels from the picture's top-left corner; only the centre is matched and scored.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from numbers import Real
from pathlib import Path

from inferra.annotation_formats import coco, csv_points, geojson, marks_json, masks
from inferra.annotation_formats.common import AnnotationError, Entry, counted
from inferra.annotation_formats.detect import detect_format, folder_files
from inferra.annotation_formats.matching import PictureIndex, picture_size
from inferra.media import kind_of
from inferra.safe_write import write_text_safely
from inferra.scoring import DEFAULT_DISTANCE, MAX_MARKS

__all__ = ["AnnotationError", "Imported", "combine", "detect_format", "read_annotations", "write_marks"]

READERS = {"marks": marks_json.read, "csv": csv_points.read, "coco": coco.read,
           "geojson": geojson.read, "masks": masks.read}
LABELS = {"marks": "a marks file", "csv": "CSV points", "coco": "COCO", "geojson": "GeoJSON",
          "masks": "an instance mask"}
NAMES_SHOWN = 3  # file names a warning spells out before it says "and N more"


@dataclass(frozen=True)
class Imported:
    """What read_annotations found. Nothing has been written yet."""

    format: str  # "marks", "csv", "coco", "geojson" or "masks"
    marked: dict[str, dict]  # picture name -> {"note", "distance", "marks"}, ready for write_marks
    classes: dict[str, int]  # class -> number of marks, over all matched pictures
    unmatched: list[str]  # names the annotations use for which no picture was found
    without_annotations: list[str]  # pictures that got no marks
    warnings: list[str]  # what a person should know, in plain sentences


@dataclass
class _Collected:
    """What has been gathered from the files so far; the lists grow as the import goes."""

    entries: list[Entry]
    warnings: list[str]
    refused: list[str]  # why each file or entry could not be used
    unmatched: list[str]  # names for which no picture was found


def _listed(names: list[str]) -> str:
    """"a, b, c and 4 more"."""
    more = len(names) - NAMES_SHOWN
    shown = ", ".join(names[:NAMES_SHOWN])
    return f"{shown} and {more} more" if more > 0 else shown


def _class_counts(marked: Mapping[str, dict]) -> dict[str, int]:
    """How many marks each class has over all the pictures."""
    return dict(Counter(m["cls"] for document in marked.values() for m in document["marks"]))


def _named_by_file(path: Path, kind: str) -> str | None:
    """The picture a file is for, in the formats that hold one picture per file; else None."""
    if kind == "marks":
        return marks_json.picture_of(path)
    return path.stem if kind in ("geojson", "masks") else None


def _read_files(files: list[Path], kind: str, cls: str | None, index: PictureIndex) -> _Collected:
    """Read every file that may belong to a picture; one that cannot be read is noted, the rest are read.

    A file whose own name fits no picture is only listed, so a large folder of masks stays quick.
    """
    result = _Collected([], [], [], [])
    for path in files:
        named = _named_by_file(path, kind)
        if named is not None and not index.find(named):
            result.unmatched.append(named)
            continue
        try:
            reading = READERS[kind](path, cls)
        except AnnotationError as error:
            result.refused.append(str(error))
            continue
        result.entries.extend(reading.entries)
        result.warnings.extend(reading.warnings)
    return result


def _match(entries: list[Entry], index: PictureIndex) -> tuple[dict[str, list[Entry]], list[str], list[str]]:
    """(entries per picture, names with no picture, warnings about names that fit several)."""
    found: dict[str, list[Entry]] = {}
    unmatched, warnings = [], []
    for entry in entries:
        candidates = index.find(entry.picture)
        if len(candidates) == 1:
            found.setdefault(candidates[0], []).append(entry)
            continue
        unmatched.append(entry.picture)
        if candidates:
            warnings.append(f"'{entry.picture}' could be any of {_listed(candidates)}, so it was not imported")
    return found, list(dict.fromkeys(unmatched)), warnings


def _check_size(name: str, entry: Entry, size: tuple[int, int] | None) -> tuple[str | None, str | None]:
    """(why the entry must be refused, a warning) from the size it states and the picture's."""
    if entry.size is None or size == entry.size:
        return None, None
    if size is None:
        return None, f"the size of {name} cannot be read, so its annotations were not checked against it"
    differs = (f"{entry.source.name}: made on {entry.size[0]} x {entry.size[1]} pixels, but the picture "
               f"{name} is {size[0]} x {size[1]}")
    return (differs, None) if entry.strict_size else (None, differs)


def _document(name: str, entries: list[Entry], path: Path, kind: str, distance: float,
              result: _Collected) -> dict | None:
    """One picture's marks document from its entries, or None when every entry was refused."""
    size = picture_size(path)
    usable = []
    for entry in entries:
        refusal, warning = _check_size(name, entry, size)
        if warning:
            result.warnings.append(warning)
        if refusal:
            result.refused.append(refusal)
        else:
            usable.append(entry)
    if not usable:
        return None
    marks = [dict(m) for entry in usable for m in entry.marks]
    if len(usable) > 1:
        result.warnings.append(f"{len(usable)} annotation entries point at {name}; their marks were added together")
    outside = size and sum(not (0 <= m["x"] <= size[0] and 0 <= m["y"] <= size[1]) for m in marks)
    if outside:
        result.warnings.append(f"{name}: {counted(outside, 'mark')} outside its {size[0]} x {size[1]} pixels; "
                               "check the annotations were made on this picture at full resolution")
    if len(marks) > MAX_MARKS:
        result.warnings.append(f"{name} has {len(marks)} marks; Inferra reads the first {MAX_MARKS}")
    note = usable[0].note or f"Imported from {usable[0].source.name} ({LABELS[kind]})."
    return {"note": note, "distance": usable[0].distance or distance, "marks": marks[:MAX_MARKS]}


def _assemble(kind: str, result: _Collected, pictures: Mapping[str, Path], index: PictureIndex,
              distance: float) -> Imported:
    """Match the entries to pictures and make each picture's marks document."""
    found, unmatched, warnings = _match(result.entries, index)
    unmatched = list(dict.fromkeys([*result.unmatched, *unmatched]))
    result.warnings.extend(warnings)
    marked = {}
    for name in (n for n in pictures if n in found):
        document = _document(name, found[name], Path(pictures[name]), kind, distance, result)
        if document is not None:
            marked[name] = document
    if result.refused and not marked and not unmatched:
        raise AnnotationError(result.refused[0])
    empty = [name for name, document in marked.items() if not document["marks"]]
    if empty:
        result.warnings.append(f"{counted(len(empty), 'picture')} marked with nothing on them: {_listed(empty)}")
    return Imported(
        format=kind,
        marked=marked,
        classes=_class_counts(marked),
        unmatched=unmatched,
        without_annotations=[n for n in index.names if n not in marked],
        warnings=list(dict.fromkeys([*result.refused, *result.warnings])),  # each said once
    )


def read_annotations(path: Path, pictures: Mapping[str, Path], distance: float = DEFAULT_DISTANCE,
                     cls: str | None = None) -> Imported:
    """Read an annotation file, or a folder of per-picture files, as marks for the given pictures.

    pictures maps each picture's file name to its path. Names are matched without regard to capitals
    or extension. distance (pixels) goes into the marks, except that a .marks.json file keeps its own.
    cls is the class for objects that name none, and for masks replaces the folder's name.
    Raises AnnotationError, with a reason, when nothing can be imported.
    """
    if not (isinstance(distance, Real) and math.isfinite(distance) and distance > 0):
        raise AnnotationError(f"the pairing distance must be a number of pixels above 0, not {distance!r}")
    path = Path(path)
    own = {Path(p).resolve() for p in pictures.values()}
    ignored: list[Path] = []
    if path.is_dir():
        kind, files, ignored = folder_files(path, own)
    else:
        kind, files = detect_format(path), [path]
        if path.resolve() in own:
            raise AnnotationError(f"{path.name}: this is one of the project's pictures, not its annotations")
    index = PictureIndex(pictures)
    result = _read_files(files, kind, cls, index)
    others = [p.name for p in ignored if kind_of(p) is None]  # pictures beside the files need no remark
    if others:
        result.warnings.append(f"left alone {counted(len(others), 'file')} beside the {kind} annotations: "
                               f"{_listed(others)}")
    return _assemble(kind, result, pictures, index, float(distance))


def combine(imports: Sequence[Imported]) -> Imported:
    """Join several imports for the same pictures, such as plaque masks and well masks, into one.

    A picture has one marks file, so writing a second import would replace the first. Each picture
    gets all the marks from every import and the first one's distance; the inputs stay as they are.
    """
    if not imports:
        raise AnnotationError("there is nothing to combine")
    marked: dict[str, dict] = {}
    warnings = [w for one in imports for w in one.warnings]
    for name in dict.fromkeys(n for one in imports for n in one.marked):
        documents = [one.marked[name] for one in imports if name in one.marked]
        marks = [dict(m) for document in documents for m in document["marks"]]
        distances = {document["distance"] for document in documents}
        if len(distances) > 1:
            warnings.append(f"{name}: the imports give different pairing distances; the first one is used")
        if len(marks) > MAX_MARKS:
            warnings.append(f"{name} has {len(marks)} marks; Inferra reads the first {MAX_MARKS}")
        note = " ".join(dict.fromkeys(document["note"] for document in documents))
        marked[name] = {"note": note, "distance": documents[0]["distance"], "marks": marks[:MAX_MARKS]}
    formats = {one.format for one in imports}
    return Imported(
        format=formats.pop() if len(formats) == 1 else "mixed",
        marked=marked,
        classes=_class_counts(marked),
        unmatched=list(dict.fromkeys(n for one in imports for n in one.unmatched)),
        without_annotations=list(dict.fromkeys(
            n for one in imports for n in one.without_annotations if n not in marked)),
        warnings=list(dict.fromkeys(warnings)),
    )


def write_marks(marks: Mapping, target: Path) -> None:
    """Write one picture's marks, {"note", "distance", "marks"}, to its .marks.json file.

    An existing file is replaced, so the caller asks first. The file is written beside the target and
    moved into place, so a reader never sees half a file and a failed write keeps the old one.
    Raises AnnotationError for marks that cannot be written, and OSError when the disk refuses.
    """
    target = Path(target)
    if not isinstance(marks.get("marks"), list):
        raise AnnotationError(f"{target.name}: marks must hold a list called marks")
    try:
        text = json.dumps(dict(marks), indent=1, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise AnnotationError(f"{target.name}: these marks cannot be written: {error}") from None
    write_text_safely(target, text)
