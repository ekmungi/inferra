"""Read a CSV of points: a header naming x and y, and optionally a class and a picture per row."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from inferra.annotation_formats.common import (
    DEFAULT_CLASS, AnnotationError, Entry, Reading, class_name, counted, load_text, mark,
)

# Column names looked for, in this order, whatever their capitals.
X_NAMES = ("x", "centroid_x")
Y_NAMES = ("y", "centroid_y")
CLASS_NAMES = ("class", "cls", "label", "type", "name")
PICTURE_NAMES = ("image", "file", "filename", "picture")
DELIMITERS = ",;\t"
# More different numbers than this in the class column suggests it numbers the objects instead.
NUMBER_CLASSES = 20


@dataclass(frozen=True)
class Columns:
    """Where each wanted column is in a row; None for a column the file does not have."""

    delimiter: str
    x: int
    y: int
    cls: int | None
    picture: int | None


def _columns(path: Path, text: str) -> Columns:
    """The columns from the header line. Raises AnnotationError when it does not name x and y."""
    header = next((line for line in text.splitlines() if line.strip()), None)
    if header is None:
        raise AnnotationError(f"{path.name}: the file is empty")
    delimiter = max(DELIMITERS, key=header.count)
    try:
        names = [name.strip().lower() for name in next(csv.reader([header], delimiter=delimiter))]
    except csv.Error as error:
        raise AnnotationError(f"{path.name}: not readable CSV: {error}") from None

    def find(wanted: tuple[str, ...]) -> int | None:
        return next((names.index(name) for name in wanted if name in names), None)

    x, y = find(X_NAMES), find(Y_NAMES)
    if x is None or y is None:
        raise AnnotationError(f"{path.name}: the first line must name the columns, with x and y (or centroid_x "
                              f"and centroid_y) among them; it reads: {header[:120]}")
    return Columns(delimiter, x, y, find(CLASS_NAMES), find(PICTURE_NAMES))


def has_points(path: Path) -> bool:
    """Whether a file's header names x and y, so a folder's unrelated CSV files are left alone."""
    try:
        _columns(path, load_text(path))
    except AnnotationError:
        return False
    return True


def _rows(path: Path, text: str, columns: Columns) -> list[tuple[int, list[str]]]:
    """The data rows after the header, each with its line number; blank rows left out."""
    reader = csv.reader(io.StringIO(text), delimiter=columns.delimiter)
    try:
        rows = [(reader.line_num, row) for row in reader if any(cell.strip() for cell in row)]
    except csv.Error as error:
        raise AnnotationError(f"{path.name}: not readable CSV at line {reader.line_num}: {error}") from None
    return rows[1:]


def _cell(row: list[str], index: int | None) -> str:
    """A row's cell, or "" when the row is short or the column is absent."""
    return row[index].strip() if index is not None and index < len(row) else ""


def _number(text: str, delimiter: str) -> str:
    """Files split by semicolons come from regions that write 1,5 for one and a half."""
    return text.replace(",", ".") if delimiter == ";" else text


def _warnings(path: Path, columns: Columns, default: str, unnamed: int, bad: list[int], classes: set[str]) -> list[str]:
    """What the import of one CSV should tell the person."""
    found = []
    if columns.cls is None:
        found.append(f"no class column: every point is class '{default}'")
    elif unnamed:
        found.append(f"{path.name}: {counted(unnamed, 'row')} without a class, imported as '{default}'")
    if bad:
        found.append(f"{path.name}: skipped {counted(len(bad), 'row')} without usable x, y and picture "
                     f"(first at line {bad[0]})")
    if len(classes) > NUMBER_CLASSES and all(name.replace(".", "", 1).isdigit() for name in classes):
        found.append(f"{path.name}: the class column holds {len(classes)} different numbers; if they number the "
                     "objects, rename that column and import again")
    return found


def read(path: Path, cls: str | None) -> Reading:
    """The points of one CSV, grouped by picture. Without a picture column the file's stem names the picture."""
    text = load_text(path)
    columns = _columns(path, text)
    rows = _rows(path, text, columns)
    default = cls or DEFAULT_CLASS
    # Without a picture column, a header with no rows still says "nothing on this picture".
    by_picture: dict[str, list[dict]] = {} if columns.picture is not None else {path.stem: []}
    unnamed, bad, classes = 0, [], set()
    for line, row in rows:
        picture = _cell(row, columns.picture) if columns.picture is not None else path.stem
        named = class_name(_cell(row, columns.cls))
        point = mark(_number(_cell(row, columns.x), columns.delimiter),
                     _number(_cell(row, columns.y), columns.delimiter), named or default)
        if point is None or not picture:
            bad.append(line)
            continue
        unnamed += named is None
        classes.add(point["cls"])
        by_picture.setdefault(picture, []).append(point)
    if rows and len(bad) == len(rows):
        raise AnnotationError(f"{path.name}: no row has numbers in x and y and names its picture "
                              f"(first problem at line {bad[0]})")
    if not by_picture:
        raise AnnotationError(f"{path.name}: holds no points")
    entries = tuple(Entry(name, tuple(marks), path) for name, marks in by_picture.items())
    return Reading(entries, tuple(_warnings(path, columns, default, unnamed, bad, classes)))
