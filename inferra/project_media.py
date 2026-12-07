"""What a project uses: the pictures, slides and videos under its images entries, and the entries that are missing.

Internal entries are read first, then external ones, and each file is listed once. A picture's name in the
project is its path in the project folder for an internal entry, "<folder name>/<path inside it>" for an
external folder and the file name for an external file. Files in the project folder that no entry covers
are not listed.
"""

from __future__ import annotations

import logging
from pathlib import Path

from inferra.media import kind_of
from inferra.project_file import SECTIONS, Entries, Problem, Project, internal_path
from inferra.sources import MediaInfo, media_id, media_in

log = logging.getLogger(__name__)

KINDS = ("images", "annotations", "other")  # the lists of a section, in the order problems are reported


def _section(project: Project, section: str) -> Entries:
    """The internal or external entries of a project."""
    return project.internal if section == "internal" else project.external


def resolved(project: Project, section: str, entry: str) -> Path:
    """Where an entry points. Raises ValueError for an entry with a null character, for an internal entry that
    leaves the project folder and for an external entry that is not a full path."""
    if "\x00" in entry:
        raise ValueError(f"The {section} entry {entry!r} holds a null character, which no path can hold, so Inferra "
                         "does not use it.")
    if section == "internal":
        return internal_path(project.folder, entry)
    path = Path(str(entry).strip())
    if not path.is_absolute():
        raise ValueError(f"The external entry {entry!r} is not a full path, so Inferra does not use it.")
    return path


def _is_folder(path: Path, entry: str) -> bool:
    """Whether an entry names a folder: as the disk says, or for a missing entry, as its slash or suffix says."""
    if path.is_dir():
        return True
    if path.is_file():
        return False
    return entry.rstrip().endswith(("/", "\\")) or kind_of(path) is None


def name_prefix(project: Project, section: str, entry: str) -> str:
    """How the names of an entry's files begin: "images/" for internal images/, "" for ./, "plates/" for an
    external folder and the whole name, such as "a.png", for a file. Raises ValueError as resolved does."""
    path = resolved(project, section, entry)
    if section == "internal":
        relative = path.relative_to(project.folder).as_posix()
        if relative == ".":
            return ""
        return relative + "/" if _is_folder(path, entry) else relative
    return f"{path.name}/" if _is_folder(path, entry) else path.name


def _media_of(project: Project, section: str, entry: str) -> list[MediaInfo]:
    """The files one images entry names; [] for an entry that is refused, missing or cannot be read."""
    try:
        path = resolved(project, section, entry)
        if path.is_dir():
            return media_in(path, project.id, prefix=name_prefix(project, section, entry))
        if path.is_file() and kind_of(path):
            return [MediaInfo(media_id(path), name_prefix(project, section, entry), path, project.id, kind_of(path))]
    except ValueError:
        return []  # entry_problems reports it
    except OSError as error:
        log.warning("cannot list %s of project %s: %s", entry, project.name, error)
    return []


def list_media(project: Project) -> list[MediaInfo]:
    """Every file a project's images entries name: internal entries first, then external, each file once."""
    found, seen = [], set()
    for section in SECTIONS:
        for entry in _section(project, section).images:
            for item in _media_of(project, section, entry):
                if item.id not in seen:
                    seen.add(item.id)
                    found.append(item)
    return found


def _paths(entries: Entries, kind: str) -> tuple[str, ...]:
    """The entries of one list of a section; a set is named by its folder."""
    if kind == "annotations":
        return tuple(s.path for s in entries.annotations)
    return entries.images if kind == "images" else entries.other


def entry_problems(project: Project) -> list[Problem]:
    """Every entry that is missing, with the full path where Inferra looked, and every refused entry with its
    reason; internal entries first, then external, and in each the images, the sets and the other files."""
    problems = []
    for section in SECTIONS:
        for kind in KINDS:
            for entry in _paths(_section(project, section), kind):
                try:
                    path = resolved(project, section, entry)
                except ValueError as error:
                    problems.append(Problem(section, kind, entry, str(error)))
                    continue
                if not path.exists():
                    problems.append(Problem(section, kind, str(path)))
    return problems


def missing_prefixes(project: Project) -> tuple[str, ...]:
    """How the names of the pictures under missing images entries begin, so their annotations are not reported
    again as annotations without a picture."""
    prefixes = []
    for section in SECTIONS:
        for entry in _section(project, section).images:
            try:
                if not resolved(project, section, entry).exists():
                    prefixes.append(name_prefix(project, section, entry))
            except ValueError:
                continue  # refused, not missing
    return tuple(dict.fromkeys(prefixes))
