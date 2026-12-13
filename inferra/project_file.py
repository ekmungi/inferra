"""The format 2 project file: each project folder holds one project_inferra_<code>.json, named by a dated code.

The code is the date the project was made or moved, as YYYYMMDD, and the first lowercase letter no other
project of that date uses, such as 20261206a. It is made once and is the project's id everywhere. The file:

    {"format": 2, "id": "20261206a", "name": "Viral plaques", "note": "", "mpp": null,
     "internal": {"images": ["images/"], "annotations": [SET], "other": []},
     "external": {"images": ["D:/plates/"], "annotations": [], "other": []},
     "models": ["plaque-counter"], "layout": {"panes": 1, "line_up": ["plaque-counter"]}}

A SET is {"path", "label", "format", "shape", "classes", "made_from"}. Internal paths are relative to the
project folder, with forward slashes; external paths are full paths. Both sections and every list are
optional. A file that cannot be read is shown with its reason and never overwritten.

A project made by the project command also holds a "handover" record (inferra.handover_record), and its file
is format 3, so an Inferra that does not know the record refuses the file instead of dropping the record.
Every other project file stays format 2.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import string
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path, PurePosixPath, PureWindowsPath

from inferra.handover_record import Handover, read_record
from inferra.json_files import positive_number, read_json
from inferra.outputs import Output, lenient_outputs
from inferra.projects import ENTRIES_MAX, NOTE_MAX, PROJECT_NAME_MAX, clean_layout, is_path, project_name
from inferra.safe_write import write_text_safely

log = logging.getLogger(__name__)

FORMAT = 2
HANDOVER_FORMAT = 3  # the format of a project file that holds a hand-over record
# The format of a project file with a set that declares outputs or holds a model's stored answers. An Inferra that
# reads only format 3 would show a model's answers as a person's annotations, so such a file gets its own number.
OUTPUTS_FORMAT = 4
FILE_PATTERN = "project_inferra_*.json"
SET_FORMATS = ("marks", "csv", "coco", "geojson", "masks")  # where a set's annotations came from
SHAPES = ("points", "boxes", "outlines", "mixed")
LABEL_MAX = 60  # characters in a set's label, as the page's label field allows
CLASS_MAX = 80  # characters in a class name, as a marks file allows
SECTIONS = ("internal", "external")
_CODE = re.compile(r"\d{8}[a-z]")
_FILE = re.compile(r"project_inferra_(\d{8}[a-z])\.json")
_DRIVE = re.compile(r"^[A-Za-z]:")


@dataclass(frozen=True)
class Problem:
    """A missing item or another problem of a project, as the status bar lists it.

    section is "internal", "external", "models" or "project"; kind is "images", "annotations", "other",
    "model" or "problem". A missing item names the full path where Inferra looked and has no message.
    """

    section: str
    kind: str
    path: str
    message: str = ""

    def to_json(self) -> dict:
        """The problem as the page reads it; the message only when there is one."""
        out = {"section": self.section, "kind": self.kind, "path": self.path}
        return {**out, "message": self.message} if self.message else out


@dataclass(frozen=True)
class SetEntry:
    """An annotation set: its folder, its label, where it came from, the shape of its objects and its classes.

    A set may also declare named outputs, such as a label for the whole picture, and may be a model's stored
    answers, which the page offers under the model and never as a person's annotations.
    """

    path: str
    label: str
    format: str = "marks"
    shape: str = "points"
    classes: tuple[str, ...] = ()
    made_from: str | tuple[str, ...] | None = None  # the original files' full paths, when Inferra converted them
    outputs: tuple[Output, ...] = ()  # the named outputs the set's files may carry beside objects
    answers_of: str = ""  # the id of the model whose stored answers the set holds; "" for a person's annotations

    def to_json(self) -> dict:
        """The fields the project file stores for the set; outputs and answers_of only when the set has them, so a
        set without them is written as it always was."""
        made_from = list(self.made_from) if isinstance(self.made_from, tuple) else self.made_from
        out = {"path": self.path, "label": self.label, "format": self.format, "shape": self.shape,
               "classes": list(self.classes), "made_from": made_from}
        if self.outputs:
            out["outputs"] = [output.to_json() for output in self.outputs]
        return {**out, "answers_of": self.answers_of} if self.answers_of else out


@dataclass(frozen=True)
class Entries:
    """One section of a project file: the images, annotation sets and other files it names."""

    images: tuple[str, ...] = ()
    annotations: tuple[SetEntry, ...] = ()
    other: tuple[str, ...] = ()

    def to_json(self) -> dict:
        """The section as the project file stores it."""
        return {"images": list(self.images), "annotations": [s.to_json() for s in self.annotations],
                "other": list(self.other)}


@dataclass(frozen=True)
class Project:
    """A project as its format 2 file describes it. Its id is the code in the file's name."""

    folder: Path
    id: str
    name: str
    note: str = ""
    mpp: float | None = None  # µm per pixel for the pictures that do not say their own
    internal: Entries = Entries()
    external: Entries = Entries()
    models: tuple[str, ...] = ()  # model ids, or full paths of model folders kept elsewhere
    layout: dict = field(default_factory=dict)
    handover: Handover | None = None  # what the project command wrote, for a project it made
    error: str = ""  # why the project file could not be read; such a project is shown but never written

    def to_json(self) -> dict:
        """The fields the project file stores: format 3 with the hand-over record when there is one, and format 4
        when a set declares outputs or holds a model's answers."""
        out = {"format": FORMAT, "id": self.id, "name": self.name, "note": self.note, "mpp": self.mpp,
               "internal": self.internal.to_json(), "external": self.external.to_json(),
               "models": list(self.models), "layout": self.layout}
        if self.handover:
            out = {**out, "format": HANDOVER_FORMAT, "handover": self.handover.to_json()}
        sets = (*self.internal.annotations, *self.external.annotations)
        return {**out, "format": OUTPUTS_FORMAT} if any(s.outputs or s.answers_of for s in sets) else out


def new_code(day: date, taken: Iterable[str]) -> str:
    """The code of a project made on day: YYYYMMDD and the first letter no known project of that day uses."""
    stamp = day.strftime("%Y%m%d")
    used = {code for code in taken if code.startswith(stamp)}
    for letter in string.ascii_lowercase:
        if stamp + letter not in used:
            return stamp + letter
    raise ValueError("Inferra has made 26 projects today already. Make the next one tomorrow.")


def is_code(text: str) -> bool:
    """Whether text is a project code: eight digits and one lowercase letter."""
    return isinstance(text, str) and _CODE.fullmatch(text) is not None


def file_name(code: str) -> str:
    """The name of the project file for a code."""
    return f"project_inferra_{code}.json"


def project_files(folder: Path) -> list[Path]:
    """The project files in a folder, in name order; [] when the folder does not exist."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted((p for p in folder.glob(FILE_PATTERN) if p.is_file()), key=lambda p: p.name.lower())


def code_of(path: Path) -> str | None:
    """The code in a project file's name, or None when the name holds none."""
    match = _FILE.fullmatch(Path(path).name)
    return match.group(1) if match else None


def fallback_id(folder: Path) -> str:
    """The id of a folder whose project file cannot be read: "folder-" and 12 hex digits, never a code."""
    where = Path(folder).resolve().as_posix().lower().encode("utf-8", "surrogatepass")  # a broken name has an id too
    return "folder-" + hashlib.sha1(where).hexdigest()[:12]


def shown_with_error(folder: Path, error: str) -> Project:
    """A project that is listed with its error, named after its folder, and never written."""
    folder = Path(folder)
    return Project(folder, fallback_id(folder), project_name(folder.name), error=error)


def _strings(raw: object, limit: int = ENTRIES_MAX, length: int | None = None) -> tuple[str, ...]:
    """The non-empty strings of a list, trimmed (and cut to length), in order and each once; anything else is ()."""
    if not isinstance(raw, list):
        return ()
    texts = (v.strip()[:length] if length else v.strip() for v in raw if isinstance(v, str) and v.strip())
    return tuple(dict.fromkeys(texts))[:limit]


def _text(raw: object, limit: int) -> str:
    """A string field trimmed and cut to limit; anything that is not a string reads as ""."""
    return raw.strip()[:limit] if isinstance(raw, str) else ""


def _made_from(raw: object) -> str | tuple[str, ...] | None:
    """The original files of a converted set: one full path, several, or None."""
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return _strings(raw) or None


def _set_entry(raw: object) -> SetEntry | None:
    """A set entry from the file, or None when it has no path or no label."""
    if not isinstance(raw, dict):
        return None
    path, label = _text(raw.get("path"), 1000), _text(raw.get("label"), LABEL_MAX)
    if not path or not label:
        return None
    return SetEntry(path, label, format=raw.get("format") if raw.get("format") in SET_FORMATS else "marks",
                    shape=raw.get("shape") if raw.get("shape") in SHAPES else "points",
                    classes=_strings(raw.get("classes"), length=CLASS_MAX), made_from=_made_from(raw.get("made_from")),
                    outputs=lenient_outputs(raw.get("outputs")), answers_of=_text(raw.get("answers_of"), CLASS_MAX).lower())


def _entries(raw: object) -> Entries:
    """A section from the file, kept as written so a refused path survives a rewrite; anything else is empty."""
    if not isinstance(raw, dict):
        return Entries()
    sets = raw.get("annotations") if isinstance(raw.get("annotations"), list) else []
    found = (_set_entry(s) for s in sets[:ENTRIES_MAX])
    return Entries(images=_strings(raw.get("images")), annotations=tuple(s for s in found if s),
                   other=_strings(raw.get("other")))


def _parsed(path: Path) -> dict:
    """The format 2, 3 or 4 object a project file holds. Raises ValueError with a plain sentence when it holds
    none."""
    try:
        raw = read_json(path)
    except (OSError, ValueError) as error:
        raise ValueError(f"The project file {path.name} cannot be read: {error}") from None
    if not isinstance(raw, dict):
        raise ValueError(f"The project file {path.name} does not hold a JSON object.")
    version = raw.get("format")
    if isinstance(version, int) and not isinstance(version, bool) and version > OUTPUTS_FORMAT:
        raise ValueError(f"The project file {path.name} was written by a newer Inferra (format {version}). "
                         "Update Inferra to open it.")
    if version not in (FORMAT, HANDOVER_FORMAT, OUTPUTS_FORMAT):
        raise ValueError(f"The project file {path.name} does not say it is format {FORMAT}, {HANDOVER_FORMAT} or "
                         f"{OUTPUTS_FORMAT}.")
    return raw


def _handover(path: Path, raw: dict) -> Handover | None:
    """The hand-over record of a format 3 or 4 file; None for format 2, which never holds one, and for a format 4
    file without one.

    Raises ValueError when a format 3 file has no record, or a file of either format a damaged one, because
    reading it as a plain project would lose the link to its export, and the next run of the command would make a
    second project.
    """
    if raw.get("format") == FORMAT or (raw.get("format") == OUTPUTS_FORMAT and "handover" not in raw):
        return None
    if "handover" not in raw:
        raise ValueError(f"The project file {path.name} is format 3 but holds no hand-over record.")
    try:
        return read_record(raw["handover"])
    except ValueError as error:
        raise ValueError(f"The project file {path.name} has a damaged hand-over record: {error}.") from None


def read_project(folder: Path) -> Project:
    """The project in a folder. Raises FileNotFoundError when the folder holds no project file.

    Two project files, a file that cannot be read, or one of another format give a project shown with an
    error that says why, so it is listed and never overwritten.
    """
    folder = Path(folder)
    files = project_files(folder)
    if not files:
        raise FileNotFoundError(f"{folder} holds no project file.")
    if len(files) > 1:
        names = ", ".join(p.name for p in files)
        return shown_with_error(folder, f"This folder holds more than one project file ({names}). "
                                        "Inferra writes to none of them until only one is left.")
    path, code = files[0], code_of(files[0])
    if code is None:
        return shown_with_error(folder, f"The project file {path.name} has no project code in its name.")
    try:
        raw = _parsed(path)
        handover = _handover(path, raw)
    except ValueError as error:
        log.warning("cannot read %s: %s", path, error)
        return shown_with_error(folder, str(error))
    models = tuple(m if is_path(m) else m.lower() for m in _strings(raw.get("models")))
    return Project(folder, code, _text(raw.get("name"), PROJECT_NAME_MAX) or project_name(folder.name),
                   note=_text(raw.get("note"), NOTE_MAX), mpp=positive_number(raw.get("mpp")),
                   internal=_entries(raw.get("internal")), external=_entries(raw.get("external")), models=models,
                   layout=clean_layout(raw.get("layout")), handover=handover)


def write_project(project: Project) -> Path:
    """Store a project's file whole, through a temporary file, and return its path.

    Raises ValueError for a project shown with an error, an id that is not a code, or a folder that holds
    another project file.
    """
    if project.error:
        raise ValueError(f"{project.name}: {project.error} Repair or delete the file first.")
    if not is_code(project.id):
        raise ValueError(f"{project.name}: {project.id!r} is not a project code.")
    target = Path(project.folder) / file_name(project.id)
    others = [p.name for p in project_files(project.folder) if p.name.lower() != target.name.lower()]
    if others:
        raise ValueError(f"{project.name}: the folder holds another project file ({', '.join(others)}), "
                         "so Inferra does not write a second one.")
    write_text_safely(target, json.dumps(project.to_json(), indent=2))
    return target


def internal_path(folder: Path, entry: str) -> Path:
    """Where an internal entry points inside the project folder. Raises ValueError when it leaves the folder."""
    folder = Path(folder)
    text = str(entry).strip().replace("\\", "/")
    parts = [p for p in text.split("/") if p not in ("", ".")]
    leaves = (text.startswith("/") or _DRIVE.match(text) is not None or ".." in parts
              or PureWindowsPath(text).anchor != "" or PurePosixPath(text).is_absolute())
    path = folder.joinpath(*parts)
    if leaves or not path.resolve().is_relative_to(folder.resolve()):
        raise ValueError(f"The internal entry {entry!r} leaves the project folder, so Inferra does not use it.")
    return path


def as_entry(text: str, is_folder: bool) -> str:
    """An entry as Inferra writes it: forward slashes, and a folder ending with one."""
    entry = str(text).strip().replace("\\", "/")
    if entry == "/":  # a whole drive on a POSIX system stays as it is
        return entry
    if not is_folder:
        return entry.rstrip("/")
    return (entry.rstrip("/") or ".") + "/"


def _section(project: Project, section: str) -> Entries:
    """The internal or external entries of a project. Raises ValueError for another section name."""
    if section not in SECTIONS:
        raise ValueError(f"{section!r} is not a section of a project file.")
    return project.internal if section == "internal" else project.external


def _same_path(a: str, b: str) -> bool:
    """Whether two set paths name the same folder, whatever their slashes and capitals."""
    return a.replace("\\", "/").rstrip("/").casefold() == b.replace("\\", "/").rstrip("/").casefold()


def with_set(project: Project, entry: SetEntry) -> Project:
    """The project with an internal set added, or replacing the internal set with the same path."""
    sets = project.internal.annotations
    if any(_same_path(s.path, entry.path) for s in sets):
        sets = tuple(entry if _same_path(s.path, entry.path) else s for s in sets)
    else:
        sets = (*sets, entry)[:ENTRIES_MAX]
    return replace(project, internal=replace(project.internal, annotations=sets))


def with_entries(project: Project, section: str, images: Sequence[str]) -> Project:
    """The project with more images entries in a section, each once."""
    entries = _section(project, section)
    grown = replace(entries, images=tuple(dict.fromkeys([*entries.images, *images]))[:ENTRIES_MAX])
    return replace(project, **{section: grown})
