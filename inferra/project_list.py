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
from collections.abc import Iterable
from pathlib import Path

from inferra.annotation_sets import SETS_FOLDER
from inferra.project_file import Entries, Project, code_of, project_files, write_project
from inferra.projects import NOTE_MAX, PROJECT_FILE, check_project_name, folders_in, project_name

log = logging.getLogger(__name__)

LIST_FILE = ".projects.json"  # hidden, so the data folder's scan skips it
IMAGES_FOLDER = "images"  # the project subfolder for pictures, slides and videos kept inside the project


def _full(folder: Path) -> Path:
    """A folder's full path, resolved where the disk allows it."""
    try:
        return Path(folder).resolve()
    except OSError:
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


def read_outside(data_dir: Path) -> list[Path]:
    """The project folders outside the data folder that Inferra knows; an unreadable list reads as []."""
    path = Path(data_dir) / LIST_FILE
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        entries = raw["outside"] if "outside" in raw else raw.get("open", [])  # "open" is what format 1 wrote
        if not isinstance(entries, list):
            raise ValueError("the list of folders is not a list")
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
        log.warning("cannot read %s, so only the projects in the data folder are listed: %s", path, error)
        return []
    return _once(data_dir, (Path(p.strip()) for p in entries if isinstance(p, str) and p.strip()))


def write_outside(data_dir: Path, folders: Iterable[Path]) -> None:
    """Store the outside project folders, each once, as full paths; folders in the data folder are left out."""
    target = Path(data_dir) / LIST_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    paths = [str(p) for p in _once(data_dir, folders)]
    partial = target.with_name(LIST_FILE + ".part")
    partial.write_text(json.dumps({"outside": paths}, indent=2), encoding="utf-8")
    partial.replace(target)  # a reader never sees half a file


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
