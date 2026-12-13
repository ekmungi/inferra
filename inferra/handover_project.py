"""Finding and making the Inferra project of a hand-over folder: what the project command writes.

The project of an export is found by the export id in its hand-over record (inferra.handover_record), never by
its path. A new project is built in a hidden folder of the data folder and renamed to its final name under the
data folder's lock, so the project list never shows half a project and a new project gets a code no other
project holds. A stopped build leaves only a hidden folder, which a later run removes once it is an hour old.

An update changes only what the record says the command wrote: the pictures, the reference set, the sets of
stored answers, and the models that joined or left the manifest. It is planned before the project's lock and planned again on the file as it is
on disk under the lock, so a change the app made in between is kept.
"""

from __future__ import annotations

import functools
import logging
import os
import re
import shutil
import time
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from inferra.annotation_sets import SETS_FOLDER
from inferra.file_lock import DATA_FOLDER, held
from inferra.handover_read import Handed, Model, Refusal
from inferra.handover_record import Handover
from inferra.objects import shape_of
from inferra.project_file import LABEL_MAX, Entries, Project, SetEntry, as_entry, new_code, read_project, write_project
from inferra.project_list import (IMAGES_FOLDER, LIST_FILE, absent_unknown, data_folders, folder_key, known_codes,
                                  read_known, read_outside, remembered_codes)
from inferra.projects import ENTRIES_MAX, check_project_name, is_path
from inferra.scoring import read_marks

log = logging.getLogger(__name__)

BUILD_PREFIX = ".inferra-new-"  # hidden, so the project list skips a folder still being built
BUILD_MAX_AGE = 3600.0  # seconds after which a build folder is a stopped creation, never one still running
REFERENCE_LABEL = "Reference standard"
ANSWERS_LABEL = "{model} (stored answers)"  # the label of a model's answers set; cut to a set label's length
READ_TRIES = 3  # reads of a project file that cannot be read, in case another program is writing it
READ_PAUSE = 0.2  # seconds between those reads
FOLDER_MAX = 56  # characters of a folder name, leaving room for " 2" within a project name's 60
_NOT_IN_FOLDER = re.compile(r'[<>:"/\\|?*\x00-\x1f]')  # what a folder name cannot hold on every system


@dataclass(frozen=True)
class Outcome:
    """What the command did: created, updated or unchanged; the project now; the manifest's ids of the models it
    lists; and the warnings, one for each model left out and each output of a kind Inferra does not show."""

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


def _away(data_dir: Path, folder: Path) -> str:
    """Why the command stops when the export's project is in an outside folder that cannot be reached."""
    return (f"the project of this export is in {folder}, which cannot be reached now; connect its drive and run the "
            f"command again. If that folder is gone for good, take it off Inferra's list by removing its path from "
            f'"outside" in {Path(data_dir) / LIST_FILE}, keeping the file valid JSON')


def away_warnings(data_dir: Path) -> tuple[str, ...]:
    """A warning for each outside folder that cannot be reached and of which the list remembers nothing, for a run
    that made a new project: it may have been made a second time."""
    return tuple(f"the project folder {folder} on Inferra's list cannot be reached, and Inferra does not know which "
                 "project it holds; if it holds this export's project, a second project was made now, and the "
                 "command says so once the folder is back" for folder in absent_unknown(data_dir))


def find_project(data_dir: Path, export_id: str) -> Project | None:
    """The project made from the export with export_id, among the data folder's projects and the outside ones
    Inferra remembers; None when there is none.

    Raises Refusal when two projects come from the export, when a project file still cannot be read, because it
    might come from the export too and a second project for one export is harder to undo than a refusal, and when
    the list remembers that a folder that cannot be reached now holds the export's project.
    """
    seen, matches, unreadable, known = set(), [], [], read_known(data_dir)
    for folder in [*data_folders(data_dir), *read_outside(data_dir)]:
        key = folder_key(folder)
        if key in seen:
            continue
        if not _reachable(folder):
            if key in known and known[key].export_id == export_id:
                raise Refusal(_away(data_dir, folder))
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
    return SetEntry(as_entry(str(handed.marks_folder), True), REFERENCE_LABEL, "marks", shape_of(marks), handed.classes,
                    outputs=handed.outputs)


def answers_sets(handed: Handed) -> tuple[SetEntry, ...]:
    """Each model's stored answers as an external set that names its model, so the page offers it under the model
    and never as a person's annotations."""
    return tuple(SetEntry(as_entry(str(found.folder), True), ANSWERS_LABEL.format(model=found.model)[:LABEL_MAX],
                          "marks", classes=found.classes, outputs=found.outputs, answers_of=found.model)
                 for found in handed.answers)


def picture_entries(handed: Handed) -> tuple[str, ...]:
    """Each picture as an external file entry: its full path."""
    return tuple(as_entry(str(picture.path), False) for picture in handed.pictures)


def runnable(handed: Handed) -> tuple[Model, ...]:
    """The manifest's models that have a folder; a model with only stored answers is not one Inferra can run."""
    return tuple(m for m in handed.models if m.folder is not None)


def record(handed: Handed, images: tuple[str, ...], annotations: str, left_out: dict[str, str]) -> Handover:
    """The hand-over record of what the command wrote: every model of the manifest that has a folder, the ones the
    exporter did not check, the ones left out at this run, and the answers sets."""
    models = runnable(handed)
    return Handover(folder=str(handed.folder), export_id=handed.export_id, revision=handed.revision, images=images,
                    annotations=annotations, models=tuple((m.id, str(m.folder)) for m in models),
                    unchecked=tuple(m.id for m in models if not m.packaged),
                    left_out=tuple(m.id for m in models if m.id in left_out),
                    answers=tuple((s.answers_of, s.path) for s in answers_sets(handed)))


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


class Appeared(Exception):
    """Another run made the export's project while this run waited for the data folder's lock."""

    def __init__(self, project: Project):
        super().__init__(f"the project {project.name} was made from this export while this run waited")
        self.project = project


def create(data_dir: Path, handed: Handed, models: tuple[Model, ...], left_out: dict[str, str], day: date) -> Outcome:
    """Make the project of a hand-over folder in data_dir, listing the readable models, and return the outcome.

    The slow reads happen before the data folder's lock; under it the project gets a code no project holds, its
    file is written in a hidden build folder, and that folder is renamed to the project's folder. Raises Appeared
    when, under the lock, the export already has a project, which another run made meanwhile.
    """
    data_dir = Path(data_dir)
    images, reference = picture_entries(handed), reference_set(handed)
    data_dir.mkdir(parents=True, exist_ok=True)
    clean_build_folders(data_dir, time.time())
    build = data_dir / f"{BUILD_PREFIX}{uuid.uuid4().hex[:12]}"
    for sub in (IMAGES_FOLDER, SETS_FOLDER):
        (build / sub).mkdir(parents=True)
    with held(data_dir, DATA_FOLDER):
        # Two runs on one export both find no project before the lock; the second must not make another
        made = find_project(data_dir, handed.export_id)
        if made is not None:
            shutil.rmtree(build, ignore_errors=True)
            raise Appeared(made)
        code = new_code(day, known_codes([*data_folders(data_dir), *read_outside(data_dir)]) | remembered_codes(data_dir))
        final = data_dir / folder_name(handed.name, handed.export_id, (p.name for p in data_dir.iterdir()))
        write_project(Project(build, code, handed.name, internal=Entries(images=(f"{IMAGES_FOLDER}/",)),
                              external=Entries(images=images, annotations=(reference, *answers_sets(handed))),
                              models=tuple(str(m.folder) for m in models),
                              handover=record(handed, images, reference.path, left_out)))
        os.rename(build, final)
    return Outcome("created", read_project(final), tuple(m.id for m in models),
                   warnings(left_out) + handed.skipped + away_warnings(data_dir))


def _key(entry: str) -> str:
    """An entry as the system compares it: a full path resolved, and in one case on Windows; a model id as it is."""
    return folder_key(Path(entry)) if is_path(entry) else entry


def _remembered() -> Callable[[str], str]:
    """_key with a memory for one update, so the plan made under the project's lock reuses the paths resolved for
    the plan made before it, and resolves only entries that changed in between: resolving is slow on a synced
    drive, and the app's saves wait for the lock."""
    return functools.lru_cache(maxsize=None)(_key)


def _planned_models(project: Project, handed: Handed, readable: dict[str, Model], left_now: dict[str, str],
                    key: Callable[[str], str] = _key) -> tuple[tuple[str, ...], dict[str, str], tuple[str, ...],
                                                            tuple[str, ...]]:
    """The project's model entries after the update, the models left out, the manifest's ids of the models listed,
    and the warnings. A model that left the manifest is removed; one whose folder moved is replaced where it is
    listed; one new in the manifest, or left out last time, is added when it reads now. The others stay as the file
    has them, so a model a person removed stays removed, and a listed model that cannot be read now stays listed."""
    stored, manifest = project.handover, {m.id: m for m in runnable(handed)}
    recorded = dict(stored.models)
    gone = {key(path) for model, path in recorded.items() if model not in manifest}
    moved = {key(recorded[m]): str(manifest[m].folder) for m in manifest if m in recorded}
    entries = [moved.get(key(entry), entry) for entry in project.models if key(entry) not in gone]
    keys, left_out = {key(entry) for entry in entries}, {}
    for model in manifest.values():
        if model.id in recorded and model.id not in stored.left_out:
            continue
        if model.id not in readable:
            left_out[model.id] = left_now.get(model.id, "Inferra cannot read it")
        elif key(str(model.folder)) not in keys:
            entries.append(str(model.folder))
            keys.add(key(str(model.folder)))
    listed = tuple(m.id for m in manifest.values() if key(str(m.folder)) in keys)
    stays = tuple(f'model "{m}" stays listed, but {left_now[m]}' for m in listed if m in left_now)
    return tuple(entries), left_out, listed, warnings(left_out) + stays


def _planned(project: Project, handed: Handed, images: tuple[str, ...], reference: SetEntry,
             readable: dict[str, Model], left_now: dict[str, str], key: Callable[[str], str] = _key) -> Outcome:
    """The project after the update, as an outcome: the recorded pictures, reference set and answers sets replaced
    by the new ones, keeping the person's label for the reference set and every set a person added, the models
    planned, and a new record."""
    stored = project.handover
    old_images, new_keys = {key(e) for e in stored.images}, {key(e) for e in images}
    kept = tuple(e for e in project.external.images if key(e) not in old_images and key(e) not in new_keys)
    # An answers folder is inside the hand-over folder and so the exporter's: a set at such a path, recorded or
    # not, is replaced by the answers set, so the record always says what the project lists
    new_answers = answers_sets(handed)
    old_answers = {key(path) for _, path in stored.answers} | {key(s.path) for s in new_answers}
    sets = [s for s in project.external.annotations if key(s.path) not in old_answers]
    at = next((i for i, s in enumerate(sets) if stored.annotations and key(s.path) == key(stored.annotations)), None)
    if at is None:
        sets.insert(0, reference)
    else:
        sets[at] = replace(reference, label=sets[at].label or REFERENCE_LABEL)
    sets += new_answers
    models, left_out, listed, said = _planned_models(project, handed, readable, left_now, key)
    changed = replace(project, models=models, handover=record(handed, images, reference.path, left_out),
                      external=replace(project.external, images=images + kept, annotations=tuple(sets)))
    return Outcome("updated", changed, listed, said + handed.skipped)


def _too_many(project: Project) -> str:
    """Why the project would list more than ENTRIES_MAX entries in a list, which Inferra would cut without a
    word when it reads the file; "" when it would not."""
    for what, items in (("files", project.external.images), ("annotation sets", project.external.annotations),
                        ("models", project.models)):
        if len(items) > ENTRIES_MAX:
            return (f"the update would give the project {project.name} {len(items)} {what}, with the ones a person "
                    f"added; a project lists at most {ENTRIES_MAX}")
    return ""


def is_unchanged(project: Project, handed: Handed) -> bool:
    """Whether the project needs no update: the same revision, the same hand-over folder, and no model left out."""
    stored = project.handover
    return (stored is not None and stored.revision == handed.revision and not stored.left_out
            and folder_key(Path(stored.folder)) == folder_key(handed.folder))


def unchanged(project: Project, handed: Handed, models: tuple[Model, ...], left_out: dict[str, str]) -> Outcome:
    """The outcome of a run that writes nothing: the models the project lists, and a warning for each of those
    that cannot be read now."""
    _, _, listed, said = _planned_models(project, handed, {m.id: m for m in models}, left_out)
    return Outcome("unchanged", project, listed, said + handed.skipped)


def update(project: Project, handed: Handed, models: tuple[Model, ...], left_out: dict[str, str]) -> Outcome:
    """Bring the project made from the export up to date, changing only what the command wrote.

    Raises Refusal when the update would pass a list's limit, before any lock. Under the project's lock the file
    is read again; raises RuntimeError when it no longer holds this export's record or would pass the limit now.
    """
    images, reference, readable = picture_entries(handed), reference_set(handed), {m.id: m for m in models}
    key = _remembered()
    reason = _too_many(_planned(project, handed, images, reference, readable, left_out, key).project)
    if reason:
        raise Refusal(reason)
    with held(project.folder, project.name):
        fresh = read_project(project.folder)
        if fresh.error or fresh.id != project.id or fresh.handover is None or fresh.handover.export_id != handed.export_id:
            raise RuntimeError(f"the project {project.name} changed while the command ran; run the command again")
        plan = _planned(fresh, handed, images, reference, readable, left_out, key)
        reason = _too_many(plan.project)
        if reason:
            raise RuntimeError(reason)
        write_project(plan.project)
    return replace(plan, project=read_project(project.folder))
