"""What the page does to projects: create, open, close, change settings, add files and models, and each project's
description for the project list.

The Library holds the shared state (the listing, the open media and the loaded models); these functions change
project files and the list of outside folders through it, and tell it to scan again afterwards. A change to a
project's file happens under Library.changing, and a new code is given under the data folder's lock, because
the project command may write at the same moment.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from inferra.annotation_sets import SetIndex
from inferra.case_keys import KEY_MAX, key_map
from inferra.file_lock import DATA_FOLDER, held
from inferra.label_results import answers_json, is_answers
from inferra.move_v1 import MoveFailed, move_project, undo_journal
from inferra.plugins import ModelSpec, model_id
from inferra.project_checks import model_problems
from inferra.project_file import (Project, as_entry, code_of, fallback_id, internal_path, new_code, project_files,
                                  with_entries, write_project)
from inferra.project_list import (Listed, adopt_folder, data_folders, folder_key, is_inside, known_codes,
                                  new_project_folder, read_outside, remembered_codes, write_outside)
from inferra.project_media import list_media
from inferra.projects import ENTRIES_MAX, PROJECT_FILE, is_path
from inferra.sources import Added, refusal

log = logging.getLogger(__name__)


def offered(project: Project, specs: list[ModelSpec]) -> list[str]:
    """The ids of the models a project offers, in its order. A model folder named by its full path takes the id
    Inferra gave that folder, which is its name unless another model's folder has the same name."""
    by_folder = {folder_key(spec.folder): spec.id for spec in specs}
    ids = [by_folder.get(folder_key(Path(m)), model_id(Path(m).name)) if is_path(m) else m for m in project.models]
    return list(dict.fromkeys(ids))


def _ids(models) -> tuple[str, ...]:
    """Model ids as a project file stores them: lower case, each once, in order."""
    return tuple(dict.fromkeys(str(m).strip().lower() for m in models if str(m).strip()))


def known_models(models, known: set[str]) -> tuple[str, ...]:
    """Model ids from the page, each once. Raises ValueError for a path or an unknown id: a model folder joins a
    project only through the server's own dialog, never through a path the page sends."""
    ids = _ids(models)
    unknown = [m for m in ids if is_path(m) or m not in known]
    if unknown:
        raise ValueError(f"Unknown model: {', '.join(unknown[:3])}. Add a model folder with its button instead.")
    return ids


def _set_json(index: SetIndex) -> dict:
    """An annotation set as the project list names it."""
    entry = index.entry
    return {"id": index.id, "label": entry.label, "shape": entry.shape, "format": entry.format,
            "section": index.section, "classes": list(entry.classes),
            "outputs": [output.to_json() for output in entry.outputs]}


def _unchecked(project: Project, specs: list[ModelSpec]) -> list[str]:
    """The models the project's hand-over record says the exporter did not check, by the ids Inferra lists them
    under; [] for a project without a record."""
    if project.handover is None:
        return []
    keys = key_map(project, specs)
    found = (keys.get(model[:KEY_MAX].lower()) for model in project.handover.unchecked)
    return [model for model in found if model is not None]


def _cover(listed: Listed) -> str | None:
    """The id of the file whose thumbnail stands for the project: its first picture, else its first file; None
    without any."""
    pictures = [item for item in listed.media if item.kind == "picture"] or list(listed.media)
    return pictures[0].id if pictures else None


def describe(listed: Listed, specs: list[ModelSpec], models_dir: Path | None) -> dict:
    """A project as the page's project list shows it, with its problems, the models it names that are missing, and
    the models its hand-over record says the exporter did not check, by Inferra's ids. "sets" are the human
    annotation sets, "answers" the sets of a model's stored answers, and "cover" the file to show for the project."""
    project = listed.project
    problems = [*listed.problems, *model_problems(project, {spec.id for spec in specs}, models_dir)]
    return {"id": project.id, "name": project.name, "note": project.note, "folder": str(project.folder),
            "mpp": project.mpp, "files": len(listed.media), "kinds": dict(Counter(m.kind for m in listed.media)), "cover": _cover(listed),
            "models": offered(project, specs), "layout": project.layout, "error": project.error,
            "sets": [_set_json(index) for index in listed.sets if not is_answers(index)],
            "answers": [answers_json(index) for index in listed.sets if is_answers(index)],
            "problems": [p.to_json() for p in problems],
            "inside_data": listed.inside_data, "unchecked": _unchecked(project, specs)}


def _same(a: Path, b: Path) -> bool:
    """Whether two paths name the same folder, as the system compares names."""
    return folder_key(a) == folder_key(b)


def _taken(library, listed: list[Listed]) -> frozenset[str]:
    """Every code a known project uses: those listed, and those in the names of the project files on disk now,
    readable or not, which include a project another program has just made."""
    folders = [*data_folders(library.data_dir), *read_outside(library.data_dir)]
    return frozenset({x.project.id for x in listed} | known_codes(folders) | remembered_codes(library.data_dir))


def _giving_codes(library):
    """The data folder's lock, held from choosing a new code to writing its project file, so a project the
    project command makes at the same moment cannot get the same code."""
    library.data_dir.mkdir(parents=True, exist_ok=True)
    return held(library.data_dir, DATA_FOLDER)


def _remember(library, folder: Path) -> None:
    """Put a folder outside the data folder on the list of outside folders, so it is listed from now on."""
    if not is_inside(library.data_dir, folder):
        write_outside(library.data_dir, [*read_outside(library.data_dir), folder])


def create(library, name: str, parent: Path | None = None, note: str = "", mpp: float | None = None,
           models=()) -> str:
    """Make a new project's folder, images/, annotations/ and project file, and return its code.

    The folder is made in the data folder unless another parent folder is given, which then goes on the list
    of outside folders. Raises ValueError for a name that cannot be a folder name or an unknown model, and
    FileExistsError when a folder of that name, in any mix of capitals, exists already.
    """
    ids = known_models(models, {spec.id for spec in library.models()})  # checked before anything is made
    listed = library.listed()  # scanned before the lock, because a scan reads every project
    with _giving_codes(library):
        code = new_code(library.clock(), _taken(library, listed))
        project = new_project_folder(Path(parent) if parent else library.data_dir, name, code, note=note, mpp=mpp,
                                     models=ids)
    _remember(library, project.folder)
    library.forget_scan()
    return project.id


def _listed_at(library, folder: Path) -> Listed | None:
    """The listed project whose folder is folder, or None."""
    return next((x for x in library.listed() if _same(x.project.folder, folder)), None)


def _refuse_copy(library, folder: Path) -> None:
    """Raise FileExistsError, naming both folders, when the folder's one project file has the code of a project
    listed from another folder: one folder is then a copy of the other, and a code names one project only."""
    files = project_files(folder)
    code = code_of(files[0]) if len(files) == 1 else None
    holder = next((x for x in library.listed() if code and x.project.id == code
                   and not _same(x.project.folder, folder)), None)
    if holder is not None:
        raise FileExistsError(f"The project in {folder} has the same code as the project in {holder.project.folder}, "
                              "so one folder is a copy of the other. Inferra lists only one of them, so that each "
                              "project keeps one id.")


def _make_project(library, folder: Path) -> str | None:
    """Move a format 1 folder to format 2, or give a plain folder a project file covering all of it; returns why
    that failed, or None. A move that fails puts every file back, and so does one a journal says was interrupted
    before it is tried again."""
    try:
        undo_journal(folder)
        listed = library.listed()
        with _giving_codes(library):
            code = new_code(library.clock(), _taken(library, listed))
            if (folder / PROJECT_FILE).exists():
                move_project(folder, code)
            else:
                adopt_folder(folder, code)
    except (MoveFailed, OSError, ValueError) as error:  # MoveRefused is a ValueError
        log.error("could not open %s as a project: %s", folder, error)
        return str(error)
    return None


def open_folder(library, folder: Path) -> str:
    """List a project folder from anywhere and return its id.

    A folder with a format 2 project file is listed as it is, a format 1 folder is moved to format 2, and a
    folder with neither gets a format 2 file covering the whole folder, moving nothing. A folder listed already
    is only chosen again, unless it is listed because its move failed, which is then tried again. A folder whose
    move fails, or that holds two project files, is listed with the reason and its fallback id is returned.
    Raises ValueError for a path that is not a folder, a whole drive, the data folder or a folder deeper inside
    it, and FileExistsError for a copy of a project that is listed from another folder.
    """
    folder = Path(folder).resolve()
    if not folder.is_dir():
        raise ValueError(f"{folder}: not a folder")
    if folder.parent == folder:
        raise ValueError("A whole drive cannot be a project. Choose a folder on it.")
    # Only the folders right inside the data folder are listed from it, so a project file anywhere else in it
    # would never be shown
    if is_inside(library.data_dir, folder) and not _same(folder.parent, library.data_dir):
        raise ValueError("This folder is the data folder or lies inside one of its projects. "
                         "Choose a project folder of the data folder, or a folder elsewhere.")
    same = _listed_at(library, folder)
    if same is not None and not (same.project.error and not project_files(folder)):
        return same.project.id
    if project_files(folder):
        _refuse_copy(library, folder)
    else:
        library.record_failure(folder, _make_project(library, folder))
    _remember(library, folder)
    library.forget_scan()
    listed = _listed_at(library, folder)
    return listed.project.id if listed else fallback_id(folder)


def close(library, project_id: str) -> None:
    """Take an outside project off the list, close its files and unload the models no other project offers.
    Nothing on disk changes. Raises ValueError for a project in the data folder, which is always listed, and
    HTTPException 404 for an unknown project."""
    listed = library.listing(project_id)
    if listed.inside_data:
        raise ValueError("The projects in the data folder are always listed, so this one cannot be closed.")
    rest = [f for f in read_outside(library.data_dir) if not _same(f, listed.project.folder)]
    write_outside(library.data_dir, rest)
    library.record_failure(listed.project.folder, None)
    library.release({m.id for m in listed.media})


def merged_models(on_disk: tuple[str, ...], disk_ids: list[str], shown: list[str], wanted: list[str],
                  entry_for: Callable[[str], str]) -> tuple[str, ...]:
    """The model entries to store when a person changed the ticks from shown to wanted.

    on_disk are the entries in the file now and disk_ids their ids. When the file still holds the models the
    window showed, wanted is stored in the person's order. Otherwise another program changed the list while the
    window was open, so only the person's changes are applied to it: each entry on disk stays, in its order,
    unless the person unticked it, and each newly ticked model is added at the end. entry_for gives the entry
    to store for a model id.
    """
    if set(disk_ids) == set(shown):
        return tuple(entry_for(m) for m in wanted)
    unticked = set(shown) - set(wanted)
    kept = tuple(entry for entry, model in zip(on_disk, disk_ids) if model not in unticked)
    added = tuple(entry_for(m) for m in wanted if m not in shown and m not in disk_ids)
    return kept + added


def save_settings(library, project_id: str, name: str, note: str, mpp: float | None, models: list[str],
                  shown_models: list[str] | None = None) -> None:
    """Store a project's name, note, resolution and models, as Project settings shows them.

    Model folders the project names by full path are kept unless their model was unticked. shown_models are the
    models the window showed ticked when it opened: with them, only the person's changes are applied to the
    models on disk now (merged_models), so a model another program added meanwhile stays. Without them, as from
    a page opened before Inferra 0.4, the list is replaced. Raises HTTPException 404 for an unknown project and
    ValueError for an empty name or a damaged file.
    """
    name = name.strip()
    if not name:
        raise ValueError("Give the project a name.")
    specs = library.models()  # read before the lock, because it reads every model card
    with library.changing(project_id) as project:
        # A ticked model that the project names by a folder's path keeps that path, so the folder stays found
        by_id = {offered(replace(project, models=(m,)), specs)[0]: m for m in project.models if is_path(m)}
        wanted = known_models(models, {spec.id for spec in specs} | set(by_id))
        if shown_models is None:
            entries = tuple(by_id.get(m, m) for m in wanted)
        else:
            disk_ids = [offered(replace(project, models=(m,)), specs)[0] for m in project.models]
            entries = merged_models(project.models, disk_ids, list(_ids(shown_models)), list(wanted),
                                    lambda m: by_id.get(m, m))
        write_project(replace(project, name=name, note=note.strip(), mpp=mpp, models=entries[:ENTRIES_MAX]))
    library.forget_scan()


def _covered(project: Project, path: Path) -> bool:
    """Whether an internal images entry of the project covers a path in its folder already."""
    target = path.resolve()
    for entry in project.internal.images:
        try:
            covers = internal_path(project.folder, entry).resolve()
        except ValueError:
            continue  # a refused entry covers nothing
        if target == covers or (covers.is_dir() and target.is_relative_to(covers)):
            return True
    return False


def add_files(library, project_id: str, paths: list[Path]) -> Added:
    """Add files and folders to a project's images entries; returns how many files are new, and each refused
    path with the reason. A path inside the project folder becomes an internal entry, any other an external one."""
    listed = library.listing(project_id)
    project, home = listed.project, listed.project.folder.resolve()
    refused, internal, external = [], [], []
    for path in (Path(p) for p in paths):
        reason = refusal(path)
        if reason is None and path.resolve().is_relative_to(home) and _covered(project, path):
            reason = f"{path.name}: already in the project"
        if reason:
            refused.append(reason)
        elif path.resolve().is_relative_to(home):
            internal.append(as_entry(path.resolve().relative_to(home).as_posix(), path.is_dir()))
        else:
            external.append(as_entry(str(path.resolve()), path.is_dir()))
    if not internal and not external:
        return Added(0, refused)
    with library.changing(project_id) as fresh:
        updated = with_entries(with_entries(fresh, "internal", internal), "external", external)
        if updated == fresh:
            return Added(0, refused)
        write_project(updated)
    library.forget_scan()
    return Added(len({m.id for m in list_media(updated)} - {m.id for m in listed.media}), refused)


def add_model(library, project_id: str, folder: Path) -> None:
    """Offer a model folder in a project: by id when it sits in the models folder, otherwise by its full path."""
    folder = Path(folder).resolve()
    inside = library.models_dir is not None and folder.parent == Path(library.models_dir).resolve()
    entry = model_id(folder.name) if inside else str(folder)
    with library.changing(project_id) as project:
        if entry in project.models:
            return
        write_project(replace(project, models=(*project.models, entry)[:ENTRIES_MAX]))
    library.forget_scan()
