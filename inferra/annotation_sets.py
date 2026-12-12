"""Annotation sets: each set is a folder holding one "<picture stem>.marks.json" per picture.

A new set Inferra makes goes to annotations/<slug>/, the slug made from its label. Each file keeps the
fields of a marks file and adds the picture it belongs to, by its name in the project:

    {"picture": "images/IMG_6456.png", "note": "", "distance": 10, "marks": [{"x": 120.5, "y": 88.0, "cls": "plaque"}]}

A picture's annotations are found by that field, never by the file name, so two pictures with one stem get
a.marks.json and a-2.marks.json. File names are compared without regard to capitals and picture names in
one Unicode form (NFC). Inferra writes only into internal sets, never into a folder outside the project.
"""

from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType

from inferra.annotations import write_marks
from inferra.json_files import read_json
from inferra.project_file import LABEL_MAX, SET_FORMATS, Problem, Project, SetEntry
from inferra.project_media import resolved
from inferra.projects import RESERVED_NAMES
from inferra.scoring import MARKS_SUFFIX, read_marks

__all__ = ["DEFAULT_LABEL", "LABEL_MAX", "SETS_FOLDER", "SetIndex", "check_label", "find_set", "free_file_name",
           "index_set", "new_set", "read_document", "set_id", "set_slug", "shown_sets", "write_document"]

log = logging.getLogger(__name__)

DEFAULT_LABEL = "Human annotations"
SETS_FOLDER = "annotations"  # the project subfolder that holds the sets Inferra makes
NAMES_SHOWN = 3  # file names a problem spells out before it says "and N more"


@dataclass(frozen=True)
class SetIndex:
    """One set as found on disk: its id, where it is listed, its folder, the file for each picture it holds
    (by picture name in NFC) and the problems of its files."""

    id: str
    section: str
    entry: SetEntry
    folder: Path
    files: Mapping[str, Path]
    problems: tuple[Problem, ...]

    def file_for(self, picture: str) -> Path | None:
        """The set's file for a picture, by its name in the project, or None when the set holds none."""
        return self.files.get(_nfc(picture))


def _nfc(text: str) -> str:
    """Text in the one Unicode form names are compared in."""
    return unicodedata.normalize("NFC", text)


def _folded(name: str) -> str:
    """A file name as names are compared: one Unicode form, capitals ignored."""
    return _nfc(name).casefold()


def _listed(names: list[str]) -> str:
    """"a, b, c and 4 more"."""
    more = len(names) - NAMES_SHOWN
    shown = ", ".join(names[:NAMES_SHOWN])
    return f"{shown} and {more} more" if more > 0 else shown


def set_id(section: str, path: str) -> str:
    """A set's id: 12 hex digits from its section and folder, whatever the folder's slashes and capitals."""
    folder = _folded(str(path).replace("\\", "/").rstrip("/"))
    return hashlib.sha1(f"{section}:{folder}".encode("utf-8", "surrogatepass")).hexdigest()[:12]


def check_label(label: str) -> str:
    """A set's label, trimmed. Raises ValueError, with a reason a person can act on, when it cannot be one."""
    label = str(label).strip()
    if not label:
        raise ValueError("Give the annotation set a label.")
    if len(label) > LABEL_MAX:
        raise ValueError(f"An annotation set label may have at most {LABEL_MAX} characters.")
    return label


def _unique(base: str, suffix: str, taken: Iterable[str]) -> str:
    """base + suffix, or base-2 + suffix, base-3 + suffix and so on, the first that no taken name uses."""
    used = {_folded(name) for name in taken}
    candidate, number = base + suffix, 2
    while _folded(candidate) in used:
        candidate, number = f"{base}-{number}{suffix}", number + 1
    return candidate


def set_slug(label: str, taken: Iterable[str]) -> str:
    """The folder name of a new set: its label in lowercase with hyphens, made unique against taken names."""
    slug = re.sub(r"\s+", "-", _nfc(str(label)).strip().lower())
    slug = re.sub(r"-+", "-", re.sub(r"[^\w.-]", "-", slug)).strip("-.") or "set"
    first, dot, rest = slug.partition(".")
    if first in RESERVED_NAMES:  # Windows cannot make a folder called con, nul, com1 and the like
        slug = f"{first}-set{dot}{rest}"
    return _unique(slug, "", taken)


def free_file_name(stem: str, taken: Iterable[str]) -> str:
    """The file name for a picture's annotations: "<stem>.marks.json", made unique against taken names."""
    return _unique(_nfc(stem), MARKS_SUFFIX, taken)


def shown_sets(project: Project) -> list[tuple[str, SetEntry]]:
    """The sets the page shows: internal ones, then external ones Inferra can read as they are (marks files).
    A set whose path is refused is left out, as entry_problems reports it."""
    listed = [("internal", e) for e in project.internal.annotations]
    listed += [("external", e) for e in project.external.annotations if e.format == "marks"]
    shown = []
    for section, entry in listed:
        try:
            resolved(project, section, entry.path)
        except ValueError:
            continue
        shown.append((section, entry))
    return shown


def _picture_of(path: Path) -> str | None:
    """The picture a set file names, or None when it names none or cannot be read."""
    try:
        raw = read_json(path)
    except (OSError, ValueError) as error:
        log.warning("cannot read %s: %s", path, error)
        return None
    picture = raw.get("picture") if isinstance(raw, dict) else None
    return picture.strip() if isinstance(picture, str) and picture.strip() else None


def _cached_picture(path: Path, cache: dict) -> str | None:
    """The picture a set file names, read again only when the file's time or size changed since the last read."""
    try:
        stat = path.stat()
    except OSError:
        return None
    stamp = (stat.st_mtime_ns, stat.st_size)
    held = cache.get(path)
    if held is None or held[:2] != stamp:
        held = (*stamp, _picture_of(path))
        cache[path] = held  # the cache is the caller's, kept between listings on purpose
    return held[2]


def _problems(section: str, folder: Path, nameless: list[str], doubled: list[str]) -> tuple[Problem, ...]:
    """One problem for the files that name no picture and one for those whose picture another file names."""
    problems = []
    if len(nameless) == 1:
        problems.append(Problem(section, "annotations", str(folder), "An annotation file in this set does not say which "
                                f"picture it belongs to, so it is not shown: {nameless[0]}."))
    elif nameless:
        problems.append(Problem(section, "annotations", str(folder), f"{len(nameless)} annotation files in this set do "
                                f"not say which picture they belong to, so they are not shown: {_listed(nameless)}."))
    if len(doubled) == 1:
        problems.append(Problem(section, "annotations", str(folder), "An annotation file in this set is for a picture "
                                f"that another file of the set has already, so it is not shown: {doubled[0]}."))
    elif doubled:
        problems.append(Problem(section, "annotations", str(folder), f"{len(doubled)} annotation files in this set are "
                                "for pictures that other files of the set have already, so they are not shown: "
                                f"{_listed(doubled)}."))
    return tuple(problems)


def index_set(project: Project, section: str, entry: SetEntry, cache: dict) -> SetIndex:
    """A set as found on disk: the file for each picture, and the problems of its files.

    A missing folder indexes as empty (entry_problems reports it). The picture of each file is read through
    cache, {path: (mtime_ns, size, picture)}. Raises ValueError for an internal set that leaves the project folder.
    """
    folder = resolved(project, section, entry.path)
    files, nameless, doubled = {}, [], []
    paths = sorted(folder.glob("*" + MARKS_SUFFIX), key=lambda p: (_folded(p.name), p.name)) if folder.is_dir() else []
    for path in paths:
        picture = _cached_picture(path, cache) if path.is_file() else None
        if picture is None:
            nameless.append(path.name)
        elif _nfc(picture) in files:
            doubled.append(f"{path.name} ({picture})")
        else:
            files[_nfc(picture)] = path
    return SetIndex(set_id(section, entry.path), section, entry, folder, MappingProxyType(files),
                    _problems(section, folder, nameless, doubled))


def read_document(path: Path) -> dict | None:
    """A set file as {"picture", "note", "distance", "marks"}, or None when it cannot be read."""
    marks = read_marks(path)
    if marks is None:
        return None
    return {"picture": _picture_of(Path(path)) or "", **marks}


def write_document(index: SetIndex, picture: str, document: Mapping) -> Path:
    """Write one picture's annotations into an internal set and return the file's path.

    The picture's existing file is replaced; otherwise a free name is made from the picture's stem. Raises
    ValueError for a set outside the project folder, AnnotationError for annotations that cannot be written
    and OSError when the disk refuses.
    """
    if index.section != "internal":
        raise ValueError(f"The annotation set {index.entry.label!r} is outside the project folder, "
                         "and Inferra never writes there.")
    target = index.file_for(picture)
    if target is None:
        index.folder.mkdir(parents=True, exist_ok=True)
        taken = [p.name for p in index.folder.iterdir()]
        target = index.folder / free_file_name(PurePosixPath(picture).stem, taken)
    write_marks({"picture": picture, **{k: v for k, v in document.items() if k != "picture"}}, target)
    return target


def find_set(project: Project, label: str) -> SetEntry | None:
    """The internal set with a label, whatever its capitals, or None."""
    wanted = _folded(str(label).strip())
    return next((e for e in project.internal.annotations if _folded(e.label) == wanted), None)


def check_not_outside(project: Project, label: str) -> None:
    """Refuse an import label that an external set of the project has, whatever its capitals and Unicode form.

    A second set of that name, made by hand inside the project, could be read as the outside one, such as the
    ground truth of an export. Raises ValueError with the reason.
    """
    wanted = _folded(str(label).strip())
    taken = next((e for e in project.external.annotations if _folded(e.label) == wanted), None)
    if taken is not None:
        raise ValueError(f'This project already has an annotation set called "{taken.label}" outside the project '
                         "folder, where Inferra never writes. Choose another label for the imported annotations.")


def new_set(project: Project, label: str, format: str, made_from: str | tuple[str, ...] | None) -> SetEntry:
    """Make the folder of a new internal set and return its entry; the caller adds it to the project file.

    Raises ValueError for a label that cannot be one, the label of an external set, or a format Inferra does not
    know.
    """
    label = check_label(label)
    check_not_outside(project, label)
    if format not in SET_FORMATS:
        raise ValueError(f"{format!r} is not a format Inferra reads annotations from.")
    parent = Path(project.folder) / SETS_FOLDER
    taken = [p.name for p in parent.iterdir()] if parent.is_dir() else []
    taken += [PurePosixPath(e.path.replace("\\", "/").rstrip("/")).name for e in project.internal.annotations]
    slug = set_slug(label, taken)
    (parent / slug).mkdir(parents=True)
    return SetEntry(f"{SETS_FOLDER}/{slug}/", label, format, "points", (), made_from)
