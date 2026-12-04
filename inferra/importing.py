"""Annotations taken into a project: which pictures they fit, a summary for the window, and writing the marks.

The window first asks for a preview: the chosen annotation files are read against the project's pictures and
the pictures chosen beside them (inferra.annotations), and the result waits on the server under an id. When
the project is created or saved, the window sends that id and the marks are written, one file per picture.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from inferra.annotations import AnnotationError, Imported, combine, read_annotations, write_marks
from inferra.media import kind_of
from inferra.sources import MediaInfo, media_id, media_in

SAMPLE = 5  # names of unmatched annotations shown in the summary


@dataclass(frozen=True)
class Pending:
    """Annotations read and waiting to be written: the result, and the path of each picture it names."""

    imported: Imported
    paths: dict[str, Path]


def chosen_media(paths: list[Path]) -> list[MediaInfo]:
    """The media in chosen folders and files, named as a project lists them ("shots/a.png", "single.png")."""
    found = []
    for path in paths:
        if path.is_dir():
            found += media_in(path, "", prefix=f"{path.name}/")
        elif path.is_file() and kind_of(path):
            found.append(MediaInfo(media_id(path), path.name, path, "", kind_of(path)))
    return found


def read_all(annotations: list[Path], media: list[MediaInfo], distance: float) -> Pending:
    """Read every chosen annotation path against the pictures. A path that cannot be used becomes a warning;
    raises AnnotationError when none can."""
    pictures = {m.name: m.path for m in media if m.kind != "video"}
    results, errors = [], []
    for path in annotations:
        try:
            results.append(read_annotations(path, pictures, distance=distance))
        except AnnotationError as error:
            errors.append(str(error))
    if not results:
        raise AnnotationError(errors[0] if errors else "Choose an annotation file or folder.")
    imported = combine(results)
    if errors:
        imported = replace(imported, warnings=[*imported.warnings, *errors])
    return Pending(imported, pictures)


def summary(imported: Imported, with_marks: set[str]) -> dict:
    """What the window shows before anything is written."""
    marked = imported.marked
    return {"format": imported.format, "pictures": len(marked), "objects": sum(len(m["marks"]) for m in marked.values()),
            "classes": imported.classes, "without": len(imported.without_annotations),
            "unmatched": len(imported.unmatched), "unmatched_sample": imported.unmatched[:SAMPLE],
            "warnings": imported.warnings, "have_marks": len(with_marks & set(marked))}


def write_all(library, pending: Pending, distance: float, replace_marks: bool) -> dict:
    """Write each picture's marks where the library keeps them; a picture that has marks there already is left
    alone unless replace_marks. Returns how many pictures were written and skipped."""
    written = skipped = 0
    for name, marks in pending.imported.marked.items():
        item = library.media().get(media_id(pending.paths[name]))
        if item is None:  # a picture chosen but refused when the files were added
            skipped += 1
            continue
        target = library.marks_path(item)
        if target.is_file() and not replace_marks:
            skipped += 1
            continue
        if pending.imported.format != "marks":  # a marks file keeps its own matching distance
            marks = {**marks, "distance": distance}
        target.parent.mkdir(parents=True, exist_ok=True)
        write_marks(marks, target)
        written += 1
    return {"written": written, "skipped": skipped}
