"""Annotations taken into a project: which pictures they fit, a summary for the window, and writing them.

The window first asks for a preview: the chosen annotation files are read against the project's pictures and
the pictures chosen beside them (inferra.annotations), and the result waits on the server under an id. When
the project is created or saved, the window sends that id with a set label, and the annotations are written
into the project's internal set with that label, one file per picture. A set that does not exist yet is made,
and it records the original files it was converted from. The summary and the set name the shape of the objects:
points, boxes, outlines or mixed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from inferra.annotation_sets import check_not_outside, write_document
from inferra.annotations import AnnotationError, Imported, combine, read_annotations
from inferra.media import kind_of
from inferra.objects import merge_shapes, shape_of
from inferra.project_file import CLASS_MAX, SET_FORMATS
from inferra.sources import MediaInfo, media_id, media_in

SAMPLE = 5  # names of unmatched annotations shown in the summary


@dataclass(frozen=True)
class Pending:
    """Annotations read and waiting to be written: the result, the path of each picture it names, the full
    path of each annotation file or folder that could be read and, in the same order, the format of each."""

    imported: Imported
    paths: dict[str, Path]
    sources: tuple[str, ...] = ()
    formats: tuple[str, ...] = ()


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
    results, read, errors = [], [], []
    for path in annotations:
        try:
            results.append(read_annotations(path, pictures, distance=distance))
        except AnnotationError as error:
            errors.append(str(error))
        else:
            read.append(str(path))
    if not results:
        raise AnnotationError(errors[0] if errors else "Choose an annotation file or folder.")
    imported = combine(results)
    if errors:
        imported = replace(imported, warnings=[*imported.warnings, *errors])
    return Pending(imported, pictures, tuple(read), tuple(r.format for r in results))


def summary(imported: Imported, with_marks: set[str]) -> dict:
    """What the window shows before anything is written, the shape of the objects read included."""
    marked = imported.marked
    return {"format": imported.format, "pictures": len(marked), "objects": sum(len(m["marks"]) for m in marked.values()),
            "classes": imported.classes, "without": len(imported.without_annotations),
            "unmatched": len(imported.unmatched), "unmatched_sample": imported.unmatched[:SAMPLE],
            "warnings": imported.warnings, "have_marks": len(with_marks & set(marked)),
            "shape": shape_of(m for document in marked.values() for m in document["marks"])}


def _made_from(sources: Iterable[str]) -> str | tuple[str, ...] | None:
    """The original files a set records: one full path as a string, several as a tuple, none as None."""
    paths = tuple(dict.fromkeys(sources))
    return paths[0] if len(paths) == 1 else (paths or None)


def _set_format(pending: Pending) -> str:
    """The format a new set records: the import's, or the first file's when files of several formats were combined."""
    form = pending.formats[0] if pending.formats else pending.imported.format
    return form if form in SET_FORMATS else "marks"


def _classes_of(documents: Iterable[dict]) -> list[str]:
    """The class names the documents' annotations use, in name order, each once."""
    names = {str(m.get("cls", "")).strip()[:CLASS_MAX] for document in documents for m in document["marks"]}
    return sorted(name for name in names if name)


def _target_set(library, project_id: str, label: str, pending: Pending):
    """The project's internal set with the label, as it is on disk now; made, with its originals, when missing.

    Raises ValueError when an external set of the project has the label (annotation_sets.check_not_outside)."""
    check_not_outside(library.project(project_id), label)
    found = library.set_for(project_id, label)
    if found is not None:
        return found
    return library.add_set(project_id, label, _set_format(pending), _made_from(pending.sources))


def _set_shape(index, written: dict[str, dict]) -> str:
    """The set's shape once the written documents, by picture name, are in it, from the set as it was before.

    The shape of what was written replaces the set's when every file the set had was replaced (a new set has
    none), and is merged with it otherwise. Documents without objects say nothing about the shape.
    """
    objects = [m for document in written.values() for m in document["marks"]]
    if not objects:
        return index.entry.shape
    replaced = {index.file_for(name) for name in written} - {None}
    added = shape_of(objects)
    return added if len(replaced) == len(index.files) else merge_shapes(index.entry.shape, added)


def _store_set(library, project_id: str, index, pending: Pending, written: dict[str, dict]) -> None:
    """Record in the project file the classes, original files and shape that the written annotations, by picture
    name, give the set."""
    entry = index.entry
    old = entry.made_from if isinstance(entry.made_from, tuple) else (entry.made_from,) if entry.made_from else ()
    classes = tuple(dict.fromkeys([*entry.classes, *_classes_of(written.values())]))
    updated = replace(entry, classes=classes, made_from=_made_from([*old, *pending.sources]),
                      shape=_set_shape(index, written))
    if updated != entry:
        library.update_set(project_id, updated)


def write_all(library, project_id: str, pending: Pending, distance: float, replace_marks: bool, label: str) -> dict:
    """Write each picture's annotations into the project's internal set with the label, made when it is missing.

    A picture that has a file in the set already is left alone unless replace_marks, and a picture that is not
    in the project (chosen, but refused when the files were added) is skipped. Returns how many pictures were
    written and skipped. The set records the shape of the objects written (see _set_shape). Raises ValueError
    for a label that cannot be one.
    """
    own = library.media(project_id)
    index, written, skipped = None, {}, 0
    for name, document in pending.imported.marked.items():
        item = own.get(media_id(pending.paths[name]))
        if item is None:
            skipped += 1
            continue
        index = index or _target_set(library, project_id, label, pending)
        if index.file_for(item.name) is not None and not replace_marks:
            skipped += 1
            continue
        if pending.imported.format != "marks":  # a marks file keeps its own matching distance
            document = {**document, "distance": distance}
        write_document(index, item.name, document)
        written[item.name] = document
    if written:
        _store_set(library, project_id, index, pending, written)
    return {"written": len(written), "skipped": skipped}
