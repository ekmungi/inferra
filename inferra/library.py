"""The open projects, their media and the loaded models, shared by the server's request threads.

Each project is a folder holding project.json (inferra.projects), which may sit anywhere on the computer.
Its files are those in its folder and those its project.json lists by path. Only the last few media opened
are kept open, and each thumbnail is made once and kept in a hidden folder of the data folder. Beside a
file may sit its marks ("<file>.marks.json", see inferra.scoring) and its case file ("<file>.case.json",
which models saw it in training).
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import replace
from pathlib import Path

from fastapi import HTTPException

from inferra.media import open_media
from inferra.migration import migrate
from inferra.plugins import MODEL_FILE, ModelSpec, list_models, load_detector
from inferra.projects import (PROJECT_FILE, Project, check_project_name, folders_in, is_path, model_folders, project_media,
                              read_open, read_project, with_files, with_models, write_open, write_project)
from inferra.scoring import MARKS_SUFFIX, read_marks
from inferra.sources import Added, MediaInfo, added_models, refusal

log = logging.getLogger(__name__)

LOADED_MODELS = 4  # models kept in memory: one per pane
OPEN_MEDIA = 3  # the file on screen and the two opened before it stay open
THUMBNAIL_FOLDER = ".thumbnails"
CASE_SUFFIX = ".case.json"
MARKS_FOLDER = "marks"  # inside a project folder: the marks of pictures kept elsewhere
MARKS_CHOICE = "marks"  # the pane choice that shows the marks instead of a model
SEEN = ("seen", "not seen", "may have been seen")  # the only wordings a case file may use
SCAN_SECONDS = 5.0  # how long one scan of the projects is reused; new files show up within this time
NO_CASE = {"note": "", "seen": {}}


def _read_json(path: Path) -> dict:
    """A small JSON file as a dict; {} when it is missing, unreadable or not an object."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("could not read %s", path)
        return {}
    return raw if isinstance(raw, dict) else {}


def read_case(path: Path) -> dict:
    """A case file's note and {model id: SEEN wording}; unknown wordings are dropped."""
    raw = _read_json(path)
    seen = raw.get("seen") if isinstance(raw.get("seen"), dict) else {}
    return {"note": str(raw.get("note", ""))[:400], "seen": {str(k)[:80].lower(): v for k, v in seen.items() if v in SEEN}}


def offered(project: Project, specs: list[ModelSpec]) -> list[str]:
    """The ids of the models a project offers, in its order. A model folder named by its full path takes the id
    Inferra gave that folder, which is its name unless another model's folder has the same name."""
    by_folder = {str(spec.folder.resolve()).lower(): spec.id for spec in specs}
    ids = [by_folder.get(str(Path(m).resolve()).lower(), Path(m).name.lower()) if is_path(m) else m for m in project.models]
    return list(dict.fromkeys(ids))


def _ids(models) -> tuple[str, ...]:
    """Model ids as a project file stores them: lower case, each once, in order."""
    return tuple(dict.fromkeys(str(m).strip().lower() for m in models if str(m).strip()))


def _known(models, known: set[str]) -> tuple[str, ...]:
    """Model ids from the page, each once. Raises ValueError for a path or an unknown id: a model folder joins a
    project only through the server's own dialog, never through a path the page sends."""
    ids = _ids(models)
    unknown = [m for m in ids if is_path(m) or m not in known]
    if unknown:
        raise ValueError(f"Unknown model: {', '.join(unknown[:3])}. Add a model folder with its button instead.")
    return ids


def sidecar(path: Path, suffix: str) -> Path:
    """The file beside a media file that holds its marks or its case: clip.mp4 -> clip.marks.json."""
    return path.with_name(path.stem + suffix)


class Library:
    """The open projects, their media and the loaded models, shared by the request threads."""

    def __init__(self, data_dir: Path, models_dir: Path | None, device: str) -> None:
        self.data_dir, self.models_dir, self.device = Path(data_dir), Path(models_dir) if models_dir else None, device
        self._open: OrderedDict[str, object] = OrderedDict()
        self._detectors: OrderedDict[str, object] = OrderedDict()
        self._lock = threading.Lock()
        self._model_lock = threading.Lock()
        self._scan_lock = threading.Lock()
        self._projects: list[Project] = []
        self._scan: list[MediaInfo] = []
        self._scanned = -SCAN_SECONDS - 1.0

    def migrate(self) -> None:
        """Give the data folder's project folders their project.json, once (inferra.migration)."""
        written = migrate(self.data_dir, self.models())
        if written:
            log.info("wrote project.json for %s", ", ".join(written))
        self.forget_scan()

    # ---- Projects --------------------------------------------------------------------------------

    def _all(self) -> list[MediaInfo]:
        """The open projects' files, scanned again when the last scan is older than SCAN_SECONDS."""
        with self._scan_lock:
            if time.monotonic() - self._scanned > SCAN_SECONDS:
                folders = read_open(self.data_dir)
                folders = folders_in(self.data_dir) if folders is None else folders
                self._projects = [read_project(folder) for folder in folders if folder.is_dir()]
                self._scan = [item for project in self._projects for item in project_media(project)]
                self._scanned = time.monotonic()
            return self._scan

    def open_projects(self) -> list[Project]:
        """The open projects, as their project files say; a folder that is gone is left out."""
        self._all()
        return list(self._projects)

    def forget_scan(self) -> None:
        """Scan again on the next listing, as after files are added or a project file is written."""
        with self._scan_lock:
            self._scanned = -SCAN_SECONDS - 1.0

    def project(self, project_id: str | None) -> Project:
        """An open project. Raises HTTPException 404 when no open project has that id."""
        found = next((p for p in self.open_projects() if p.id == project_id), None)
        if found is None:
            raise HTTPException(404, "There is no such project.")
        return found

    def projects(self) -> list[dict]:
        """The open projects for the page, in name order whatever the capitals ("Bees" between "apples" and "demo")."""
        items, specs = self._all(), self.models()
        result = []
        for project in sorted(self.open_projects(), key=lambda p: (p.id.lower(), p.id)):
            result.append({"id": project.id, "name": project.name, "note": project.note, "folder": str(project.folder),
                           "mpp": project.mpp, "files": sum(m.project == project.id for m in items),
                           "models": offered(project, specs), "layout": project.layout, "error": project.error})
        return result

    def _keep_open(self, folders: list[Path]) -> None:
        write_open(self.data_dir, folders)
        self.forget_scan()

    def create_project(self, name: str, parent: Path | None = None, note: str = "", mpp: float | None = None,
                       models: list[str] = ()) -> str:
        """Make a new project's folder and project.json, open it, and return its id (the folder name).

        The folder is made in the data folder unless another parent folder is given. Raises ValueError for a
        name that cannot be a folder name, and FileExistsError when a folder or an open project of that name,
        in any mix of capitals, exists already.
        """
        name = check_project_name(name)
        parent = Path(parent) if parent else self.data_dir
        parent.mkdir(parents=True, exist_ok=True)
        opened = self.open_projects()
        taken = {p.name.lower() for p in parent.iterdir() if p.is_dir()} | {p.id.lower() for p in opened}
        if name.lower() in taken:
            raise FileExistsError(f"A project called {name!r} exists already.")
        folder = parent / name
        if folder.resolve().parent != parent.resolve():  # a last guard: the folder sits right in the parent folder
            raise ValueError("A project name cannot point outside the chosen folder.")
        ids = _known(models, {spec.id for spec in self.models()})  # checked before anything is made
        folder.mkdir()
        write_project(Project(folder, name, note=note.strip(), mpp=mpp, models=ids))
        self._keep_open([*(p.folder for p in opened), folder])
        return name

    def open_project(self, folder: Path) -> str:
        """Open a project folder from anywhere and return its id; a folder without project.json gets one.

        A project already open is only chosen again. Raises ValueError for a path that is not a folder or is a
        whole drive, and FileExistsError when another open project has the same folder name.
        """
        folder = Path(folder).resolve()
        if not folder.is_dir():
            raise ValueError(f"{folder}: not a folder")
        if folder.parent == folder:
            raise ValueError("A whole drive cannot be a project. Choose a folder on it.")
        opened = self.open_projects()
        same = next((p for p in opened if p.folder.resolve() == folder), None)
        if same is not None:
            return same.id
        if any(p.id.lower() == folder.name.lower() for p in opened):
            raise FileExistsError(f"A project called {folder.name!r} is open already. Close it first, or rename one of the folders.")
        project = read_project(folder)
        if not (folder / PROJECT_FILE).exists():
            write_project(project)
        self._keep_open([*(p.folder for p in opened), folder])
        return project.id

    def close_project(self, project_id: str) -> None:
        """Take a project off the open list, close its files and unload the models no open project offers.
        Nothing on disk is deleted. Raises HTTPException 404 when the project is not open."""
        project = self.project(project_id)
        rest = [p for p in self.open_projects() if p.id != project_id]
        self._keep_open([p.folder for p in rest])
        gone = {m.id for m in project_media(project)}
        with self._lock:
            for media_id in [k for k in self._open if k in gone]:
                self._open.pop(media_id)  # a run still using it keeps its own reference
        specs = self.models()
        keep = {model_id for p in rest for model_id in offered(p, specs)}
        with self._model_lock:
            for model_id in [k for k in self._detectors if k not in keep]:
                self._detectors.pop(model_id)

    def save_settings(self, project_id: str, name: str, note: str, mpp: float | None, models: list[str]) -> None:
        """Store an open project's name, note, resolution and models, as Project settings shows them.

        Model folders the project names by full path are kept unless their model was unticked. Raises
        HTTPException 404 for a project that is not open and ValueError for an empty name or a damaged file.
        """
        project = self.project(project_id)
        name = name.strip()
        if not name:
            raise ValueError("Give the project a name.")
        specs = self.models()
        # A ticked model that the project names by a folder's path keeps that path, so the folder stays found
        by_id = {offered(replace(project, models=(m,)), specs)[0]: m for m in project.models if is_path(m)}
        entries = tuple(by_id.get(m, m) for m in _known(models, {spec.id for spec in specs} | set(by_id)))
        write_project(replace(project, name=name, note=note.strip(), mpp=mpp, models=entries))
        self.forget_scan()

    def add_files(self, project_id: str, paths: list[Path]) -> Added:
        """List files and folders from elsewhere in a project's project.json; returns how many files are new."""
        project = self.project(project_id)
        refused, new = [], []
        for path in (Path(p) for p in paths):
            reason = refusal(path, project.folder)
            if reason:
                refused.append(reason)
            else:
                new.append(str(path.resolve()))
        updated = with_files(project, new)
        if updated == project:
            return Added(0, refused)
        before = {m.id for m in project_media(project)}
        write_project(updated)
        self.forget_scan()
        return Added(len({m.id for m in project_media(updated)} - before), refused)

    def add_model_to(self, project_id: str, folder: Path) -> None:
        """Offer a model folder in a project: by id when it sits in the models folder, otherwise by its full path."""
        project, folder = self.project(project_id), Path(folder).resolve()
        inside = self.models_dir is not None and folder.parent == self.models_dir.resolve()
        updated = with_models(project, [folder.name.lower() if inside else str(folder)])
        if updated != project:
            write_project(updated)
            self.forget_scan()

    # ---- Media -----------------------------------------------------------------------------------

    def media(self, project: str | None = None) -> dict[str, MediaInfo]:
        """Listed media by id; with a project, only its own."""
        return {m.id: m for m in self._all() if project is None or m.project == project}

    def info(self, media_id: str) -> MediaInfo:
        """A listed file. Raises HTTPException 404 for an unknown id."""
        item = self.media().get(media_id)
        if item is None:
            raise HTTPException(404, "unknown file")
        return item

    def _project_mpp(self, project_id: str) -> float | None:
        return next((p.mpp for p in self.open_projects() if p.id == project_id), None)

    def source(self, media_id: str):
        """The opened file for an id, closing the oldest beyond OPEN_MEDIA. Raises HTTPException 404 or 422.

        A picture that does not say its resolution takes the one its project's project.json gives.
        """
        with self._lock:
            if media_id not in self._open:
                item = self.info(media_id)
                try:
                    opened = open_media(item.path)
                except FileNotFoundError:
                    raise HTTPException(404, f"{item.name} is no longer where it was") from None
                except ValueError as error:
                    raise HTTPException(422, str(error)) from None
                if getattr(opened, "mpp", False) is None:
                    opened.mpp = self._project_mpp(item.project)
                self._open[media_id] = opened
                while len(self._open) > OPEN_MEDIA:
                    self._open.popitem(last=False)  # a run still using it keeps its own reference
            self._open.move_to_end(media_id)
            return self._open[media_id]

    def thumbnail(self, media_id: str) -> bytes:
        """A small JPEG of the file, made once and cached on disk."""
        item = self.info(media_id)
        stat = item.path.stat()
        # The file's size and time in the name give a replaced file a new thumbnail
        cached = self.data_dir / THUMBNAIL_FOLDER / f"{media_id}-{stat.st_size}-{int(stat.st_mtime)}.jpg"
        if cached.is_file():
            return cached.read_bytes()
        # A file not open already is opened only for its thumbnail, so the files open for the page stay open
        opened = self._open.get(media_id)
        try:
            source = opened or open_media(item.path)
        except (FileNotFoundError, ValueError) as error:
            raise HTTPException(422, f"{item.name} cannot be opened: {error}") from None
        try:
            picture = source.thumbnail()
        finally:
            if opened is None and hasattr(source, "close"):
                source.close()
        cached.parent.mkdir(parents=True, exist_ok=True)
        # Each writer has its own temporary file: on Windows two writers of one file collide
        partial = cached.with_name(f"{cached.stem}.{uuid.uuid4().hex}.part")
        partial.write_bytes(picture)
        try:
            partial.replace(cached)
        except PermissionError:
            partial.unlink(missing_ok=True)
        return picture

    def marks_path(self, item: MediaInfo) -> Path:
        """Where a picture's marks are written: beside it when it is in its project's folder, and otherwise in the
        project's marks folder, so Inferra never writes into a dataset folder kept elsewhere."""
        project = next((p for p in self.open_projects() if p.id == item.project), None)
        if project is None or item.path.resolve().is_relative_to(project.folder.resolve()):
            return sidecar(item.path, MARKS_SUFFIX)
        return project.folder / MARKS_FOLDER / f"{item.path.stem}-{item.id}{MARKS_SUFFIX}"

    def marks(self, media_id: str) -> dict | None:
        """The marks of a picture or slide, or None; videos carry no marks yet. Marks in the project's marks
        folder come first, then a marks file beside the picture."""
        item = self.info(media_id)
        if item.kind == "video":
            return None
        for path in dict.fromkeys((self.marks_path(item), sidecar(item.path, MARKS_SUFFIX))):
            if path.is_file():
                return read_marks(path)
        return None

    def case(self, media_id: str) -> dict:
        """The file's case file, or empty fields when it has none."""
        path = sidecar(self.info(media_id).path, CASE_SUFFIX)
        return read_case(path) if path.is_file() else NO_CASE

    # ---- Models ----------------------------------------------------------------------------------

    def models(self) -> list[ModelSpec]:
        """Every model: the examples, the models folder's, the added ones and those the open projects name by path."""
        named = [f for p in self.open_projects() for f in model_folders(p) if (f / MODEL_FILE).is_file()]
        return list_models(self.models_dir, list(dict.fromkeys(added_models(self.data_dir) + named)))

    def spec(self, model_id: str) -> ModelSpec:
        """The model's spec. Raises HTTPException 404 for an unknown model and 503 for one that cannot run."""
        specs = {spec.id: spec for spec in self.models()}
        if model_id not in specs:
            raise HTTPException(404, "unknown model")
        if not specs[model_id].available:
            raise HTTPException(503, specs[model_id].error)
        return specs[model_id]

    def is_loaded(self, model_id: str) -> bool:
        return model_id in self._detectors

    def detector(self, spec: ModelSpec):
        """The loaded detector, loading it on first use and keeping the most recent ones."""
        with self._model_lock:
            loaded = self._detectors.get(spec.id)
            if loaded is not None and loaded[0] == spec:
                self._detectors.move_to_end(spec.id)
                return loaded[1]
            detector = load_detector(spec, self.device)  # a changed model.json loads the model again
            self._detectors[spec.id] = (spec, detector)
            while len(self._detectors) > LOADED_MODELS:
                self._detectors.popitem(last=False)
            return detector
