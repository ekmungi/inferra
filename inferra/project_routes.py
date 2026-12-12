"""The project endpoints: the project list, the New project window and Project settings, opening and closing.

The page never sends a path. A path comes only from the standard dialog that the server opens on its own
computer (inferra.sources.choose_paths). The server keeps what was chosen under a random id, a "choice",
and the page names the choice by that id when it creates a project or saves its settings.
"""

from __future__ import annotations

import threading
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import AfterValidator, BaseModel, Field

from inferra import sources
from inferra.annotation_sets import DEFAULT_LABEL, LABEL_MAX, check_label, check_not_outside
from inferra.annotations import AnnotationError
from inferra.importing import chosen_media, read_all, summary, write_all
from inferra.media import kind_of
from inferra.plugins import MODEL_FILE, holds_model, model_id, read_spec
from inferra.sources import media_id, media_in

CHOICES_KEPT = 64  # the most recent choices the server remembers; an older one must be chosen again
ID_MAX = 40

# The label of the set that imported annotations go into; a label of spaces only is refused like an empty one
SetLabel = Annotated[str, Field(min_length=1, max_length=LABEL_MAX), AfterValidator(check_label)]


class ChooseRequest(BaseModel):
    """What the dialog chooses: a folder or files of media, a model folder, or the place for a new project."""

    kind: Literal["folder", "files", "model", "place", "annotation-files", "annotation-folder"]


class ProjectRequest(BaseModel):
    """A new project: a name, and optionally a note, a resolution, a place, files and models."""

    name: str = Field(max_length=200)
    note: str = Field(default="", max_length=400)
    mpp: float | None = Field(default=None, gt=0, le=1000)
    place: str | None = Field(default=None, max_length=ID_MAX)
    files: list[str] = Field(default_factory=list, max_length=50)
    models: list[str] = Field(default_factory=list, max_length=100)
    model_folders: list[str] = Field(default_factory=list, max_length=20)
    imports: list[str] = Field(default_factory=list, max_length=10)
    distance: float = Field(default=10.0, gt=0, le=10_000)
    replace_marks: bool = False
    set_label: SetLabel = DEFAULT_LABEL


class SettingsRequest(BaseModel):
    """An open project's settings as the Project settings window shows them; files and model folders are added."""

    project: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    note: str = Field(default="", max_length=400)
    mpp: float | None = Field(default=None, gt=0, le=1000)
    files: list[str] = Field(default_factory=list, max_length=50)
    models: list[str] = Field(default_factory=list, max_length=100)
    # The models ticked when the window opened; a page opened before Inferra 0.4 sends none
    shown_models: list[str] | None = Field(default=None, max_length=500)
    model_folders: list[str] = Field(default_factory=list, max_length=20)
    imports: list[str] = Field(default_factory=list, max_length=10)
    distance: float = Field(default=10.0, gt=0, le=10_000)
    replace_marks: bool = False
    set_label: SetLabel = DEFAULT_LABEL


class PreviewRequest(BaseModel):
    """Annotation files to read against an open project's pictures and the pictures chosen in the window."""

    annotations: list[str] = Field(min_length=1, max_length=20)
    files: list[str] = Field(default_factory=list, max_length=50)
    project: str | None = Field(default=None, max_length=200)
    distance: float = Field(default=10.0, gt=0, le=10_000)
    set_label: SetLabel = DEFAULT_LABEL


class ProjectRef(BaseModel):
    """An open project, by its id."""

    project: str = Field(min_length=1, max_length=200)


class Choices:
    """The paths chosen in the dialog, kept under random ids for the page to name later."""

    def __init__(self) -> None:
        self._items: OrderedDict[str, list[Path]] = OrderedDict()
        self._lock = threading.Lock()

    def keep(self, value) -> str:
        """Keep chosen paths (or a pending import) and return their id; the oldest beyond CHOICES_KEPT is forgotten."""
        choice = uuid.uuid4().hex
        with self._lock:
            self._items[choice] = value
            while len(self._items) > CHOICES_KEPT:
                self._items.popitem(last=False)
        return choice

    def paths(self, choices: list[str]) -> list[Path]:
        """The paths of several choices, in order. Raises HTTPException 400 for an id the server does not know."""
        with self._lock:
            missing = [c for c in choices if c not in self._items]
            if missing:
                raise HTTPException(400, "Something you chose earlier is no longer remembered. Choose it again.")
            return [path for c in choices for path in self._items[c]]

    def values(self, choices: list[str]) -> list:
        """The values kept under several ids, in order. Raises HTTPException 400 for an id the server does not know."""
        with self._lock:
            if any(c not in self._items for c in choices):
                raise HTTPException(400, "The annotations read earlier are no longer remembered. Add them again.")
            return [self._items[c] for c in choices]


def choose(kind: str) -> list[Path]:
    """The paths chosen in the server's own dialog, with a busy or broken dialog reported to the page."""
    try:
        return sources.choose_paths(kind)
    except sources.DialogBusy as error:
        raise HTTPException(409, str(error)) from None
    except RuntimeError as error:
        raise HTTPException(500, str(error)) from None


def describe(kind: str, paths: list[Path]) -> list[dict]:
    """What the window lists for each chosen path: its name, and how many files or which model it holds."""
    if kind == "model":
        return [_model_item(path) for path in paths]
    if kind in ("place", "annotation-files", "annotation-folder"):
        return [{"name": str(path) if kind == "place" else path.name, "files": 0} for path in paths]
    return [{"name": path.name, "files": len(media_in(path, "")) if path.is_dir() else int(kind_of(path) is not None)}
            for path in paths]


def _model_item(folder: Path) -> dict:
    """A chosen model folder: its id and name, or the reason it is not a model folder."""
    if not holds_model(folder):
        return {"name": folder.name, "error": f"{folder.name} holds no {MODEL_FILE}, so it is not a model folder."}
    try:
        spec = read_spec(model_id(folder.name), folder)
    except (ValueError, KeyError, TypeError, OSError) as error:
        return {"name": folder.name, "error": f"{folder.name}: model.json is not valid: {error}"}
    return {"name": spec.name, "id": spec.id}


def project_routes(library, runs) -> APIRouter:
    """The project endpoints on a Library and a RunManager."""
    router, choices, pendings = APIRouter(), Choices(), Choices()

    def add_parts(project_id: str, files: list[str], model_folders: list[str]) -> list[str]:
        """Add chosen files and model folders to a project; returns what was refused, with reasons."""
        refused = library.add_files(project_id, choices.paths(files)).refused if files else []
        for folder in choices.paths(model_folders):
            done = sources.add_model(library.data_dir, folder)
            refused += done.refused
            if not done.refused:
                library.add_model_to(project_id, folder)
        return refused

    @router.get("/api/projects")
    def projects(fresh: bool = False) -> list[dict]:
        """Every project; with fresh, from a new scan instead of one up to a few seconds old."""
        if fresh:
            library.forget_scan()
        return library.projects()

    @router.post("/api/choose")
    def choose_paths(request: ChooseRequest) -> dict:
        """Open the dialog; what was chosen is kept under an id, and listed for the window."""
        paths = choose("folder" if request.kind == "place" else request.kind)
        if request.kind == "model" and len(paths) > 1:
            paths = paths[:1]
        if not paths:
            return {"choice": None, "items": [], "cancelled": True}
        return {"choice": choices.keep(paths), "items": describe(request.kind, paths), "cancelled": False}

    def refuse_outside_label(project_id: str, label: str) -> None:
        """HTTPException 400 when an import's label is the label of a set the project lists outside its folder;
        404 for an unknown project."""
        try:
            check_not_outside(library.project(project_id), label)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None

    def write_marks(project_id: str, request) -> dict:
        """Write the annotations the window previewed into the set it names, after the project's files were added."""
        done = {"written": 0, "skipped": 0}
        for pending in pendings.values(request.imports):
            try:
                result = write_all(library, project_id, pending, request.distance, request.replace_marks,
                                   request.set_label)
            except ValueError as error:  # the project file cannot take the new set
                raise HTTPException(400, str(error)) from None
            done = {key: done[key] + result[key] for key in done}
        library.forget_scan()
        return done

    @router.post("/api/annotations/preview")
    def preview(request: PreviewRequest) -> dict:
        """Read the chosen annotations against the pictures, keep the result, and summarise it for the window,
        counting the pictures that have annotations in the named set already.
        A plain def, so the server's thread pool runs it: large masks take seconds to read."""
        if request.project:
            refuse_outside_label(request.project, request.set_label)
        media = list(library.media(request.project).values()) if request.project else []
        media += chosen_media(choices.paths(request.files))
        try:
            pending = read_all(choices.paths(request.annotations), media, request.distance)
        except AnnotationError as error:
            raise HTTPException(400, str(error)) from None
        index = library.set_for(request.project, request.set_label) if request.project else None
        own = library.media(request.project) if index is not None else {}
        with_marks = {name for name, path in pending.paths.items()
                      if (item := own.get(media_id(path))) is not None and index.file_for(item.name) is not None}
        return {"import": pendings.keep(pending), **summary(pending.imported, with_marks)}

    @router.post("/api/projects")
    def create_project(request: ProjectRequest) -> dict:
        place = choices.paths([request.place])[0] if request.place else None
        try:
            made = library.create_project(request.name, place, note=request.note, mpp=request.mpp, models=request.models)
        except FileExistsError as error:
            raise HTTPException(409, str(error)) from None
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        refused = add_parts(made, request.files, request.model_folders)
        return {"id": made, "refused": refused, "marks": write_marks(made, request)}

    @router.post("/api/projects/settings")
    def save_settings(request: SettingsRequest) -> dict:
        if request.imports:  # before anything is saved, because the import is written last
            refuse_outside_label(request.project, request.set_label)
        try:
            library.save_settings(request.project, request.name, request.note, request.mpp, request.models,
                                  request.shown_models)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        refused = add_parts(request.project, request.files, request.model_folders)
        return {"id": request.project, "refused": refused, "marks": write_marks(request.project, request)}

    @router.post("/api/projects/open")
    def open_project() -> dict:
        """Open the standard folder dialog on this computer and open the folder chosen as a project."""
        paths = choose("folder")
        if not paths:
            return {"id": None, "cancelled": True}
        try:
            return {"id": library.open_project(paths[0]), "cancelled": False}
        except FileExistsError as error:
            raise HTTPException(409, str(error)) from None
        except ValueError as error:
            raise HTTPException(400, str(error)) from None

    @router.post("/api/projects/close")
    def close_project(request: ProjectRef) -> dict:
        """Take an outside project off the list; its folder and project file stay as they are. A project in the
        data folder is always listed, so closing it is refused."""
        try:
            library.close_project(request.project)  # 404 for a project that is not listed
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        runs.cancel()  # a run on one of its files would have nowhere to show its result
        return {"closed": request.project}

    return router
