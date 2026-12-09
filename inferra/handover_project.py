"""Finding and making the Inferra project of a hand-over folder: what the project command writes.

The project of an export is found by the export id in its hand-over record (inferra.handover_record), never by
its path. A new project is built in a hidden folder of the data folder and renamed to its final name under the
data folder's lock, so the project list never shows half a project and a new project gets a code no other
project holds. A stopped build leaves only a hidden folder, which a later run removes once it is an hour old.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import time
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from inferra.annotation_sets import SETS_FOLDER
from inferra.file_lock import DATA_FOLDER, held
from inferra.handover_read import Handed, Model, Refusal
from inferra.handover_record import Handover
from inferra.objects import shape_of
from inferra.project_file import Entries, Project, SetEntry, as_entry, new_code, read_project, write_project
from inferra.project_list import IMAGES_FOLDER, data_folders, folder_key, known_codes, read_outside
from inferra.projects import check_project_name
from inferra.scoring import read_marks

log = logging.getLogger(__name__)

BUILD_PREFIX = ".inferra-new-"  # hidden, so the project list skips a folder still being built
BUILD_MAX_AGE = 3600.0  # seconds after which a build folder is a stopped creation, never one still running
REFERENCE_LABEL = "Reference standard"
READ_TRIES = 3  # reads of a project file that cannot be read, in case another program is writing it
READ_PAUSE = 0.2  # seconds between those reads
FOLDER_MAX = 56  # characters of a folder name, leaving room for " 2" within a project name's 60
_NOT_IN_FOLDER = re.compile(r'[<>:"/\\|?*\x00-\x1f]')  # what a folder name cannot hold on every system


@dataclass(frozen=True)
class Outcome:
    """What the command did: created, updated or unchanged; the project now; the manifest's ids of the models it
    lists; and the warnings, one for each model left out."""

    outcome: str
    project: Project
    models: tuple[str, ...]
    warnings: tuple[str, ...]


def _read_settled(folder: Path) -> Project | None:
    """The project in folder, read again a few times while it cannot be read; None when there is no project file."""
    for attempt in range(READ_TRIES):
        try:
            project = read_project(folder)
        except FileNotFoundError:
            return None
        if not project.error:
            return project
        if attempt < READ_TRIES - 1:
            time.sleep(READ_PAUSE)
    return project


def _reachable(folder: Path) -> bool:
    """Whether a folder is there now; one on a drive that is not plugged in is not."""
    try:
        return Path(folder).is_dir()
    except OSError:
        return False


def find_project(data_dir: Path, export_id: str) -> Project | None:
    """The project made from the export with export_id, among the data folder's projects and the outside ones
    Inferra remembers; None when there is none.

    Raises Refusal when two projects come from the export, or when a project file still cannot be read, because it
    might come from the export too and a second project for one export is harder to undo than a refusal.
    """
    seen, matches, unreadable = set(), [], []
    for folder in [*data_folders(data_dir), *read_outside(data_dir)]:
        key = folder_key(folder)
        if key in seen or not _reachable(folder):
            continue
        seen.add(key)
        project = _read_settled(folder)
        if project is None:
            continue
        if project.error:
            unreadable.append(project)
        elif project.handover is not None and project.handover.export_id == export_id:
            matches.append(project)
    if len(matches) > 1:
        folders = ", ".join(str(p.folder) for p in matches)
        raise Refusal(f"the projects in {folders} all come from the export {export_id}; keep one of them and run the "
                      "command again")
    if unreadable:
        broken = unreadable[0]
        raise Refusal(f"the project in {broken.folder} cannot be read ({broken.error.rstrip('.')}), and it may come "
                      "from this export; repair it, or close it in Inferra, and run the command again")
    return matches[0] if matches else None


def _cleaned(text: str) -> str:
    """text with what a folder name cannot hold made a space, runs of spaces made one, cut to FOLDER_MAX
    characters, and spaces and dots taken off its ends."""
    return re.sub(r" +", " ", _NOT_IN_FOLDER.sub(" ", text))[:FOLDER_MAX].strip(" .")


def _numbered(base: str, existing: set[str]) -> str:
    """base, or base with " 2", " 3" and so on added, whichever no name in existing (casefolded) is."""
    name, number = base, 2
    while name.casefold() in existing:
        name, number = f"{base} {number}", number + 1
    return name


def folder_name(name: str, export_id: str, existing: Iterable[str]) -> str:
    """The folder of a new project named name: the name made a folder name, or the export id when that cannot be
    one, numbered while a folder of that name exists in existing in any capitals."""
    taken = {e.casefold() for e in existing}
    # "Export <id>" always makes a folder name, because an export id that is a reserved name, such as "con", cannot
    for source in (name, export_id, f"Export {export_id}"):
        try:
            return check_project_name(_numbered(_cleaned(source), taken))
        except ValueError:
            continue
    raise ValueError(f"no folder name can be made for the export {export_id}")


def reference_set(handed: Handed) -> SetEntry:
    """The hand-over folder's marks files as an external annotation set: the folder's full path, format marks,
    the shape of its marks as Inferra finds it, the manifest's classes and the label "Reference standard"."""
    marks = []
    for path in handed.marks_files:
        document = read_marks(path)
        if document is not None:
            marks.extend(document["marks"])
    return SetEntry(as_entry(str(handed.marks_folder), True), REFERENCE_LABEL, "marks", shape_of(marks), handed.classes)


def picture_entries(handed: Handed) -> tuple[str, ...]:
    """Each picture as an external file entry: its full path."""
    return tuple(as_entry(str(picture.path), False) for picture in handed.pictures)


def record(handed: Handed, images: tuple[str, ...], annotations: str, left_out: dict[str, str]) -> Handover:
    """The hand-over record of what the command wrote: every model of the manifest with its folder, the ones the
    exporter did not check, and the ones left out at this run."""
    return Handover(folder=str(handed.folder), export_id=handed.export_id, revision=handed.revision, images=images,
                    annotations=annotations, models=tuple((m.id, str(m.folder)) for m in handed.models),
                    unchecked=tuple(m.id for m in handed.models if not m.packaged),
                    left_out=tuple(m.id for m in handed.models if m.id in left_out))


def warnings(left_out: dict[str, str]) -> tuple[str, ...]:
    """One warning for each model left out, with its reason."""
    return tuple(f'model "{model}" is left out: {reason}. The next run tries it again.'
                 for model, reason in left_out.items())


def clean_build_folders(data_dir: Path, now: float) -> None:
    """Remove the hidden build folders of creations that stopped: those older than BUILD_MAX_AGE at now."""
    for folder in Path(data_dir).iterdir():
        if not folder.name.startswith(BUILD_PREFIX) or not folder.is_dir():
            continue
        try:
            if now - folder.stat().st_mtime > BUILD_MAX_AGE:
                shutil.rmtree(folder)
        except OSError as error:  # another program may hold a file in it; the next run tries again
            log.warning("could not remove the stopped build folder %s: %s", folder, error)


def create(data_dir: Path, handed: Handed, models: tuple[Model, ...], left_out: dict[str, str], day: date) -> Outcome:
    """Make the project of a hand-over folder in data_dir, listing the readable models, and return the outcome.

    The slow reads happen before the data folder's lock; under it the project gets a code no project holds, its
    file is written in a hidden build folder, and that folder is renamed to the project's folder.
    """
    data_dir = Path(data_dir)
    images, reference = picture_entries(handed), reference_set(handed)
    data_dir.mkdir(parents=True, exist_ok=True)
    clean_build_folders(data_dir, time.time())
    build = data_dir / f"{BUILD_PREFIX}{uuid.uuid4().hex[:12]}"
    for sub in (IMAGES_FOLDER, SETS_FOLDER):
        (build / sub).mkdir(parents=True)
    with held(data_dir, DATA_FOLDER):
        code = new_code(day, known_codes([*data_folders(data_dir), *read_outside(data_dir)]))
        final = data_dir / folder_name(handed.name, handed.export_id, (p.name for p in data_dir.iterdir()))
        write_project(Project(build, code, handed.name, internal=Entries(images=(f"{IMAGES_FOLDER}/",)),
                              external=Entries(images=images, annotations=(reference,)),
                              models=tuple(str(m.folder) for m in models),
                              handover=record(handed, images, reference.path, left_out)))
        os.rename(build, final)
    return Outcome("created", read_project(final), tuple(m.id for m in models), warnings(left_out))
