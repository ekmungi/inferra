"""Preparing the data folder's projects at start: finishing interrupted moves, gathering Inferra 0.1's projects,
moving format 1 projects to format 2, and giving plain folders a project file. Nothing is deleted, and nothing
outside the data folder is changed.

Inferra 0.1 kept a project's pieces in four places: its folder in the data folder, the files added from
elsewhere in the data folder's .sources.json, the models' own model.json ("projects": [...]), and the
folder's layout.json. Inferra 0.2 gathered them into a format 1 project.json on its first start and wrote the
list of projects. So a data folder without that list is met for the first time: its folders are gathered
into project.json first (gather_v01), and then moved to format 2 like every other format 1 project.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

from inferra.file_lock import DATA_FOLDER, held
from inferra.json_files import read_json
from inferra.move_files import MoveFailed
from inferra.move_journal import undo_journal
from inferra.move_plan import JOURNAL
from inferra.move_v1 import move_project
from inferra.plugins import ModelSpec
from inferra.project_file import new_code, project_files
from inferra.project_list import (LIST_FILE, adopt_folder, data_folders, has_list, known_codes, known_out_of_date,
                                  read_outside, remembered_codes, write_outside)
from inferra.projects import LAYOUT_FILE, PROJECT_FILE, Project, check_project_name, clean_layout, folders_in, project_name
from inferra.projects import write_project as write_v1
from inferra.sources import read_sources

log = logging.getLogger(__name__)

DEMO = "demo"  # the project of the demonstration files, which alone keeps the example models
OLD_PROJECT_FILE = ('This folder still uses the old project file. Opening it again with "Open a project folder" '
                    "brings it up to date.")


def gather_v01(data_dir: Path, specs: list[ModelSpec]) -> list[str]:
    """Write a format 1 project.json into every folder of the data folder that holds no project file of either
    format, gathering what Inferra 0.1 knew of it; returns the folders' names.

    A project that had only files added from elsewhere gets a folder of its own, so nothing it listed is lost.
    """
    data_dir = Path(data_dir)
    added = read_sources(data_dir)["media"]
    _make_missing_folders(data_dir, {entry["project"] for entry in added})
    written = []
    for folder in folders_in(data_dir):
        if (folder / PROJECT_FILE).exists() or project_files(folder):
            continue
        try:
            write_v1(_gathered(folder, added, specs))
        except OSError as error:
            log.error("could not write a project file into %s: %s", folder, error)
            continue
        written.append(folder.name)
    return written


def _make_missing_folders(data_dir: Path, projects: set[str]) -> None:
    """A folder for each project named in .sources.json that has none; a name that cannot be a folder is skipped."""
    present = {folder.name.lower() for folder in folders_in(data_dir)}
    for project in projects:
        try:
            name = check_project_name(project)
        except ValueError:
            log.warning("files added to %r stay unlisted: the name cannot be a folder", project)
            continue
        if name.lower() not in present:
            (data_dir / name).mkdir(parents=True, exist_ok=True)
            present.add(name.lower())


def _gathered(folder: Path, added: list[dict], specs: list[ModelSpec]) -> Project:
    """A project.json for an Inferra 0.1 project folder, from the three places that described it."""
    key = folder.name.lower()
    files = [entry["path"] for entry in added if entry["project"].lower() == key]
    models = [spec.id for spec in specs if key in spec.projects]
    # A model that named no project was offered everywhere; the example models now stay in the demonstration
    models += [spec.id for spec in specs if not spec.projects and (not spec.example or key == DEMO)]
    return Project(folder, project_name(folder.name), files=tuple(dict.fromkeys(files)),
                   models=tuple(dict.fromkeys(models)), layout=clean_layout(_old_layout(folder)))


def _old_layout(folder: Path) -> dict:
    """The folder's layout.json, or {} when it is missing or unreadable."""
    path = folder / LAYOUT_FILE
    if not path.is_file():
        return {}
    try:
        raw = read_json(path)
    except (OSError, ValueError):
        log.warning("cannot read %s, so the project starts without a layout", path)
        return {}
    return raw if isinstance(raw, dict) else {}


def is_format_1(folder: Path) -> bool:
    """Whether a folder holds a format 1 project.json and no format 2 project file."""
    return (Path(folder) / PROJECT_FILE).is_file() and not project_files(folder)


def _here(folder: Path) -> bool:
    """Whether a folder is there now; one on a drive that is not plugged in is not."""
    try:
        return Path(folder).is_dir()
    except OSError:
        return False


def _put_back(folders: list[Path]) -> dict[Path, str]:
    """Put back every move a journal says was interrupted; returns the folders that could not be put back, with
    the reason. Their journal stays, so the next start tries again."""
    failures = {}
    for folder in folders:
        try:
            undo_journal(folder)
        except (MoveFailed, OSError) as error:
            log.error("could not put back the unfinished move of %s: %s", folder, error)
            failures[folder] = str(error)
    return failures


def _move_all(data_dir: Path, folders: list[Path], day: date, taken: frozenset[str],
              failures: dict[Path, str]) -> tuple[dict[Path, str], frozenset[str]]:
    """Move every format 1 folder to format 2 with a new code; returns the failures with the folders that failed
    added, and the codes taken now. A folder that fails stays as it was, and the others are moved still.

    The data folder's lock is held while codes are given, and only when there is a folder to move, so a start
    with nothing to prepare makes no lock file.
    """
    failures = dict(failures)
    todo = [folder for folder in folders if folder not in failures and is_format_1(folder)]
    if not todo:
        return failures, taken
    with held(data_dir, DATA_FOLDER):
        taken = taken | known_codes(data_folders(data_dir)) | remembered_codes(data_dir)  # a project the project command has just made
        for folder in todo:
            try:
                code = new_code(day, taken)
                taken = taken | {code}  # a code given to a move that fails is not given again
                move_project(folder, code)
            except (MoveFailed, OSError, ValueError) as error:  # MoveRefused is a ValueError
                log.error("%s stays in the old layout: %s", folder, error)
                failures[folder] = str(error)
    return failures, taken


def _adopt_plain(data_dir: Path, day: date, taken: frozenset[str], failures: dict[Path, str]) -> dict[Path, str]:
    """Give every data-folder folder that holds no project file of either format a format 2 file covering the
    whole folder, moving nothing; returns the failures with the folders that could not be given one added.
    Like _move_all, it holds the data folder's lock only when there is a folder to handle."""
    failures = dict(failures)
    todo = [folder for folder in data_folders(data_dir)
            if folder not in failures and not (folder / PROJECT_FILE).exists() and not project_files(folder)]
    if not todo:
        return failures
    with held(data_dir, DATA_FOLDER):
        taken = taken | known_codes(data_folders(data_dir)) | remembered_codes(data_dir)
        for folder in todo:
            try:
                code = new_code(day, taken)
                taken = taken | {code}
                adopt_folder(folder, code)
            except (OSError, ValueError) as error:  # FileExistsError is an OSError
                log.error("could not make %s a project: %s", folder, error)
                failures[folder] = str(error)
    return failures


def _list_needs_writing(data_dir: Path) -> bool:
    """Whether the list of outside folders is missing or in format 1's {"open": [...]} form. An unreadable list
    is left as it is, so nothing in it is lost."""
    path = Path(data_dir) / LIST_FILE
    if not has_list(data_dir):
        return True
    try:
        raw = read_json(path)
    except (OSError, ValueError):
        return False
    return isinstance(raw, dict) and "outside" not in raw and isinstance(raw.get("open"), list)


def _left_outside(outside: list[Path], failures: dict[Path, str]) -> dict[Path, str]:
    """The failures with each outside folder that is still format 1, or holds a journal, added with the reason
    that opening it again brings it up to date. Start-up never changes a folder outside the data folder: a copy
    of a data folder may list the original's folders."""
    left = dict(failures)
    for folder in outside:
        if is_format_1(folder) or (folder / JOURNAL).exists():
            left.setdefault(folder, OLD_PROJECT_FILE)
    return left


def prepare_projects(data_dir: Path, specs: list[ModelSpec], day: date) -> dict[Path, str]:
    """Prepare the data folder's project folders at start and return the folders that could not be prepared, with
    the reason, so the list shows them with it.

    In order: put back moves a journal says were interrupted; on a first start over Inferra 0.1 data (no list
    yet) gather its projects into project.json; move every format 1 folder to format 2, each with a new code of
    day; give plain folders a project file; and write the list when it is missing or in its old form. Folders
    on the outside list are not changed: one still in format 1 is returned with OLD_PROJECT_FILE, and opening
    it again moves it (inferra.project_actions.open_folder). A second start finds nothing to do.
    """
    data_dir = Path(data_dir)
    outside = [folder for folder in read_outside(data_dir) if _here(folder)]
    failures = _put_back(data_folders(data_dir))
    if not has_list(data_dir):
        gathered = gather_v01(data_dir, specs)
        if gathered:
            log.info("gathered Inferra 0.1's projects into project.json: %s", ", ".join(gathered))
    own = data_folders(data_dir)
    failures, taken = _move_all(data_dir, own, day, frozenset(known_codes([*own, *outside]) | remembered_codes(data_dir)), failures)
    failures = _adopt_plain(data_dir, day, taken, failures)
    if _list_needs_writing(data_dir) or known_out_of_date(data_dir):  # the second: a list Inferra 0.4 wrote
        write_outside(data_dir, read_outside(data_dir))
    return _left_outside(outside, failures)
