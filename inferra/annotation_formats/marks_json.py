"""Read Inferra's own marks files, "<picture>.marks.json", one file per picture."""

from __future__ import annotations

from pathlib import Path

from inferra.annotation_formats.common import AnnotationError, Entry, Reading, counted, load_json, unread_shapes
from inferra.json_files import positive_number
from inferra.scoring import MARKS_SUFFIX, read_marks_counted


def picture_of(path: Path) -> str:
    """The picture a marks file belongs to: a.marks.json belongs to a."""
    name = path.name
    return name[: -len(MARKS_SUFFIX)] if name.lower().endswith(MARKS_SUFFIX) else path.stem


def looks_like(data: object) -> bool:
    """Whether JSON content is a marks file's."""
    return isinstance(data, dict) and isinstance(data.get("marks"), list)


def read(path: Path, cls: str | None) -> Reading:
    """One marks file, as Inferra itself reads it, boxes and outlines included; its note and distance are kept.

    cls is not used.
    """
    raw = load_json(path)
    if not looks_like(raw):
        raise AnnotationError(f"{path.name}: not a marks file; it needs a JSON object with a list called marks")
    own = raw.get("distance")
    own = own if isinstance(own, (int, float)) and not isinstance(own, bool) and own > 0 else None
    if own is not None and positive_number(own) is None:  # opening the file would use the usual distance instead
        raise AnnotationError(f"{path.name}: holds a number too large to be a distance")
    document, unread = read_marks_counted(path)
    if document is None:  # the JSON above was read, so what read_marks refuses is the byte-order mark
        raise AnnotationError(f"{path.name}: starts with a byte-order mark, which Inferra does not read; save it "
                              "as plain UTF-8")
    marks = tuple(document["marks"])
    dropped = len(raw["marks"]) - len(marks)
    if raw["marks"] and not marks:
        raise AnnotationError(f"{path.name}: none of its {counted(dropped, 'entry')} has numbers in x and y")
    warnings = (f"{path.name}: skipped {counted(dropped, 'entry')} without numbers in x and y",) if dropped else ()
    warnings += (unread_shapes(path.name, unread),) if unread else ()
    entry = Entry(picture_of(path), marks, path, note=document["note"],
                  distance=document["distance"] if own is not None else None)
    return Reading((entry,), warnings)
