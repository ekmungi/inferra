"""The list of projects: every folder in the data folder, and the folders elsewhere that Inferra knows.

The outside folders are kept in the data folder's hidden file .projects.json, {"outside": [full paths]}.
Format 1 kept the open projects there as {"open": [...]}, which is read as the same list. A folder on a
drive that is not plugged in stays on the list, so it comes back with the drive. New project folders get
images/, annotations/ and a format 2 project file; a plain folder that is adopted gets only the file.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from inferra.annotation_sets import SETS_FOLDER, SetIndex, index_set, shown_sets
from inferra.json_files import read_json
from inferra.project_checks import file_problems
from inferra.project_file import (Entries, Problem, Project, code_of, project_files, read_project, shown_with_error,
                                  write_project)
from inferra.project_media import list_media
from inferra.projects import NOTE_MAX, PROJECT_FILE, check_project_name, folders_in, project_name
from inferra.safe_write import write_text_safely
from inferra.sources import MediaInfo

log = logging.getLogger(__name__)

LIST_FILE = ".projects.json"  # hidden, so the data folder's scan skips it
IMAGES_FOLDER = "images"  # the project subfolder for pictures, slides and videos kept inside the project
NO_PROJECT_FILE = "This folder holds no project file. Close it, or put its project file back."
PREPARED_AT_NEXT_START = "Inferra will prepare this folder the next time it starts."
NOT_READ = "Inferra could not read this project. The messages in the window Inferra runs in say why."


@dataclass(frozen=True)
class Listed:
    """A project as the list shows it: the project, whether its folder is in the data folder, its media, its
    annotation sets as found on disk and the problems of its files."""

    project: Project
    inside_data: bool
    media: tuple[MediaInfo, ...] = ()
    sets: tuple[SetIndex, ...] = ()
    problems: tuple[Problem, ...] = ()


def _full(folder: Path) -> Path:
    """A folder's full path, resolved where the disk allows it."""
    try:
        return Path(folder).resolve()
    except (OSError, ValueError):  # ValueError for a path that can never exist, such as one that is far too long
        return Path(os.path.abspath(folder))


def is_inside(data_dir: Path, folder: Path) -> bool:
    """Whether a folder sits in the data folder, or is the data folder itself."""
    return _full(folder).is_relative_to(_full(data_dir))


def has_list(data_dir: Path) -> bool:
    """Whether the data folder holds the list of outside folders yet."""
    return (Path(data_dir) / LIST_FILE).is_file()


def _once(data_dir: Path, folders: Iterable[Path]) -> list[Path]:
    """The outside folders, full paths, each once whatever its capitals on Windows, in order."""
    kept: dict[str, Path] = {}
    for folder in folders:
        full = _full(folder)
        if not is_inside(data_dir, full):
            kept.setdefault(os.path.normcase(str(full)), full)
    return list(kept.values())


@dataclass(frozen=True)
class Known:
    """What the list remembers of an outside project, so a folder on a drive that is away is still known: its
    code, and the id of the export it was made from, or None."""

    code: str
    export_id: str | None


def _read_list(data_dir: Path) -> dict:
    """The list file as stored, {} when it is missing; an unreadable list reads as {} with a warning."""
    path = Path(data_dir) / LIST_FILE
    if not path.is_file():
        return {}
    try:
        raw = read_json(path)
        if not isinstance(raw, dict):
            raise ValueError("the list is not a JSON object")
        entries = raw["outside"] if "outside" in raw else raw.get("open", [])  # "open" is what format 1 wrote
        if not isinstance(entries, list):
            raise ValueError("the list of folders is not a list")
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
        log.warning("cannot read %s, so only the projects in the data folder are listed: %s", path, error)
        return {}
    return {"outside": entries, "known": raw.get("known")}


def read_outside(data_dir: Path) -> list[Path]:
    """The project folders outside the data folder that Inferra knows; an unreadable list reads as []."""
    entries = _read_list(data_dir).get("outside", [])
    return _once(data_dir, (Path(p.strip()) for p in entries if isinstance(p, str) and p.strip()))


def _known_entry(value: object) -> Known | None:
    """A stored entry as Known, or None when it is not one."""
    if not isinstance(value, dict):
        return None
    code, export_id = value.get("code"), value.get("export_id")
    if not isinstance(code, str) or not code or not (export_id is None or isinstance(export_id, str)):
        return None
    return Known(code, export_id)


def read_known(data_dir: Path) -> dict[str, Known]:
    """What the list remembers of each outside folder, by folder_key; an entry whose folder is not on the list,
    or that is not valid, is left out."""
    stored = _read_list(data_dir).get("known")
    if not isinstance(stored, dict):
        return {}
    listed = {folder_key(folder) for folder in read_outside(data_dir)}
    found = {}
    for path, value in stored.items():
        entry = _known_entry(value)
        if entry is not None and isinstance(path, str) and path.strip() and folder_key(Path(path.strip())) in listed:
            found[folder_key(Path(path.strip()))] = entry
    return found


def remembered_codes(data_dir: Path) -> set[str]:
    """The codes of the outside projects the list remembers, also of folders that cannot be reached now."""
    return {entry.code for entry in read_known(data_dir).values()}


def _entry_of(folder: Path) -> Known | None:
    """What a reachable outside folder's project file says: its code and its export; None when it has no
    readable project file."""
    try:
        project = read_project(folder)
    except (OSError, ValueError):
        return None
    if project.error:
        return None
    return Known(project.id, project.handover.export_id if project.handover is not None else None)


def _entries(data_dir: Path, folders: list[Path]) -> dict[str, Known]:
    """The entries to store for the outside folders: from each project file that can be read now, and otherwise
    the entry stored before, so a folder on a drive that is away keeps what Inferra knew of it."""
    before = read_known(data_dir)
    found = {}
    for folder in folders:
        entry = (_entry_of(folder) if _reachable(folder) else None) or before.get(folder_key(folder))
        if entry is not None:
            found[str(folder)] = entry
    return found


def write_outside(data_dir: Path, folders: Iterable[Path]) -> None:
    """Store the outside project folders, each once, as full paths, with what is known of each project
    (read_known); folders in the data folder are left out. Inferra 0.4 reads such a list as before."""
    target = Path(data_dir) / LIST_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    paths = _once(data_dir, folders)
    known = {path: {"code": entry.code, "export_id": entry.export_id} for path, entry in _entries(data_dir, paths).items()}
    text = json.dumps({"outside": [str(p) for p in paths], "known": known}, indent=2)
    write_text_safely(target, text)  # a reader never sees half a file


def known_out_of_date(data_dir: Path) -> bool:
    """Whether a reachable outside folder's stored entry is missing or differs from its project file now."""
    before = read_known(data_dir)
    for folder in read_outside(data_dir):
        entry = _entry_of(folder) if _reachable(folder) else None
        if entry is not None and before.get(folder_key(folder)) != entry:
            return True
    return False


def absent_unknown(data_dir: Path) -> list[Path]:
    """The outside folders that cannot be reached now and of which the list remembers nothing."""
    known = read_known(data_dir)
    return [folder for folder in read_outside(data_dir) if not _reachable(folder) and folder_key(folder) not in known]


def data_folders(data_dir: Path) -> list[Path]:
    """The project folders in the data folder: every folder not hidden, in name order."""
    return folders_in(data_dir)


def known_codes(folders: Iterable[Path]) -> set[str]:
    """The codes in the names of the project files in these folders, readable or not."""
    return {code for folder in folders for path in project_files(folder) if (code := code_of(path))}


def new_project_folder(parent: Path, name: str, code: str, note: str = "", mpp: float | None = None,
                       models: tuple[str, ...] = ()) -> Project:
    """Make a new project's folder in parent, with images/, annotations/ and its project file, and return it.

    Raises ValueError for a name that cannot be a folder name, and FileExistsError when a folder of that name,
    in any mix of capitals, exists already.
    """
    name = check_project_name(name)
    parent = Path(parent)
    parent.mkdir(parents=True, exist_ok=True)
    if name.casefold() in {p.name.casefold() for p in parent.iterdir()}:
        raise FileExistsError(f"A folder called {name!r} exists already. Choose another name.")
    folder = parent / name
    if folder.resolve().parent != parent.resolve():  # a last guard: the folder sits right in the parent folder
        raise ValueError("A project name cannot point outside the chosen folder.")
    project = Project(folder, code, name, note=str(note).strip()[:NOTE_MAX], mpp=mpp,
                      internal=Entries(images=(f"{IMAGES_FOLDER}/",)), models=tuple(models))
    folder.mkdir()
    (folder / IMAGES_FOLDER).mkdir()
    (folder / SETS_FOLDER).mkdir()
    write_project(project)
    return project


def adopt_folder(folder: Path, code: str) -> Project:
    """Give a plain folder a project file whose internal images entry is the whole folder, moving nothing.

    Raises FileExistsError when the folder holds a project file of either format already.
    """
    folder = Path(folder)
    if project_files(folder) or (folder / PROJECT_FILE).exists():
        raise FileExistsError(f"{folder} holds a project file already, so it is not adopted again.")
    project = Project(folder, code, project_name(folder.name), internal=Entries(images=("./",)))
    write_project(project)
    return project


def folder_key(folder: Path) -> str:
    """A folder as the system compares folder names: full, and in one case on Windows."""
    return os.path.normcase(str(_full(folder)))


def _shown(project: Project, inside_data: bool) -> Listed:
    """A project shown with its error: nothing of it is listed but that error."""
    return Listed(project, inside_data, problems=tuple(file_problems(project, (), ())))


def _sets(project: Project, cache: dict) -> tuple[SetIndex, ...]:
    """The sets the project shows, as found on disk; a set folder the disk refuses to list is left out."""
    found = []
    for section, entry in shown_sets(project):
        try:
            found.append(index_set(project, section, entry, cache))
        except OSError as error:
            log.warning("cannot list the annotation set %s of %s: %s", entry.path, project.folder, error)
    return tuple(found)


def read_folder(folder: Path, inside_data: bool, failure: str | None, cache: dict) -> Listed:
    """A project folder as the list shows it: its media, its sets and the problems of its files.

    A failure, such as a move to format 2 that did not work, shows the folder with that reason. cache is the
    caller's {set file: (mtime_ns, size, picture)}, kept between listings. Raises FileNotFoundError when the
    folder holds no format 2 project file.
    """
    folder = Path(folder)
    if failure:
        return _shown(shown_with_error(folder, failure), inside_data)
    project = read_project(folder)
    if project.error:
        return _shown(project, inside_data)
    media = tuple(list_media(project))
    sets = _sets(project, cache)
    return Listed(project, inside_data, media, sets, tuple(file_problems(project, media, sets)))


def _reachable(folder: Path) -> bool:
    """Whether a folder is there now; one on a drive that is not plugged in is not."""
    try:
        return Path(folder).is_dir()
    except OSError:
        return False


def _copy_error(first: Path, code: str) -> str:
    """Why a folder whose code another folder holds already is shown with an error."""
    return (f"This folder holds a copy of the project in {first}, with the same code {code}. Inferra shows only "
            "the first, so that each project keeps one id.")


def list_projects(data_dir: Path, outside: Sequence[Path], failures: Mapping[Path, str], cache: dict) -> list[Listed]:
    """Every project: the data folder's folders in name order, then the outside folders in the list's order.

    The first folder that holds a code keeps it, and a later folder with the same code, a copy, is shown with
    an error naming the first. An outside folder that cannot be reached is left out but stays on the list; an
    outside folder without a project file is shown with that reason. A data-folder folder without a format 2
    file, such as one copied in while Inferra runs, is shown with PREPARED_AT_NEXT_START and nothing is written
    to it. A project that cannot be read for any other reason is shown with NOT_READ. failures maps folders to
    the reason their move failed.
    """
    failed = {folder_key(folder): reason for folder, reason in failures.items()}
    candidates = [(folder, True) for folder in data_folders(data_dir)] + [(Path(f), False) for f in outside]
    found, holders, seen = [], {}, set()
    for folder, inside in candidates:
        if folder_key(folder) in seen or not _reachable(folder):
            continue
        seen.add(folder_key(folder))
        try:
            listed = read_folder(folder, inside, failed.get(folder_key(folder)), cache)
        except FileNotFoundError:  # a listing writes nothing: a data-folder folder waits for the next start
            listed = _shown(shown_with_error(folder, PREPARED_AT_NEXT_START if inside else NO_PROJECT_FILE), inside)
        except Exception:  # whatever is wrong with one project, the others are still listed
            log.exception("could not read the project in %s", folder)
            listed = _shown(shown_with_error(folder, NOT_READ), inside)
        code = listed.project.id
        if code in holders:
            listed = _shown(shown_with_error(folder, _copy_error(holders[code], code)), inside)
        elif not listed.project.error:
            holders[code] = folder
        found.append(listed)
    return found
