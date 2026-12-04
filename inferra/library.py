"""The media and models the server shares between requests.

Each project is a folder under the data folder (data/cells/, data/traffic/); files at the top of the
data folder belong to the project "general". Files added with the picture button join the project they
were added to. Only the last few media opened are kept open, and each thumbnail is made once and kept
in a hidden folder of the data folder. Beside a file may sit its marks ("<file>.marks.json", see
inferra.scoring) and its case file ("<file>.case.json", which models saw it in training). A project
folder may hold layout.json: the panes and the model in each that its files open with.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path

from fastapi import HTTPException

from inferra.media import open_media
from inferra.plugins import ModelSpec, list_models, load_detector
from inferra.scoring import MARKS_SUFFIX, read_marks
from inferra.sources import MediaInfo, added_media, added_models, media_in

log = logging.getLogger(__name__)

GENERAL = "general"  # the project of files at the top of the data folder
LOADED_MODELS = 4  # models kept in memory: one per pane
OPEN_MEDIA = 3  # the file on screen and the two opened before it stay open
THUMBNAIL_FOLDER = ".thumbnails"
CASE_SUFFIX = ".case.json"
LAYOUT_FILE = "layout.json"
MARKS_CHOICE = "marks"  # the pane choice that shows the marks instead of a model
SEEN = ("seen", "not seen", "may have been seen")  # the only wordings a case file may use
LAYOUTS = (1, 2, 4)
SCAN_SECONDS = 5.0  # how long one scan of the data folder is reused; new files show up within this time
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


def read_layout(path: Path) -> dict:
    """A project's layout, keeping only well-formed fields: panes and line_up (model ids or "marks")."""
    raw, layout = _read_json(path), {}
    if raw.get("panes") in LAYOUTS:
        layout["panes"] = raw["panes"]
    if isinstance(raw.get("line_up"), list):
        layout["line_up"] = [str(m)[:80].lower() for m in raw["line_up"]][: LAYOUTS[-1]]
    return layout


PROJECT_NAME_MAX = 60
FORBIDDEN_IN_NAME = set('<>:"/\\|?*')  # characters a folder name cannot hold on every system
RESERVED_NAMES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def check_project_name(name: str) -> str:
    """A new project's folder name, trimmed. Raises ValueError, with a reason a person can act on, when it cannot be one."""
    name = str(name).strip()
    if not name:
        raise ValueError("Give the project a name.")
    if len(name) > PROJECT_NAME_MAX:
        raise ValueError(f"A project name may have at most {PROJECT_NAME_MAX} characters.")
    if name.startswith("."):
        raise ValueError("A project name cannot start with a dot.")
    if any(c in FORBIDDEN_IN_NAME or ord(c) < 32 for c in name):
        raise ValueError('A project name cannot hold any of these characters: < > : " / \\ | ? *')
    if name.endswith((".", " ")) or name.split(".")[0].strip().lower() in RESERVED_NAMES:
        raise ValueError(f"{name!r} cannot be a folder name on Windows. Choose another name.")
    return name


def project_name(project: str) -> str:
    """How the page names a project: "car-tracking" becomes "Car tracking"."""
    words = re.sub(r"[-_]+", " ", project).strip()
    return words[:1].upper() + words[1:] if words else project


def sidecar(path: Path, suffix: str) -> Path:
    """The file beside a media file that holds its marks or its case: clip.mp4 -> clip.marks.json."""
    return path.with_name(path.stem + suffix)


class Library:
    """Listed and opened media, and loaded models, shared by the request threads."""

    def __init__(self, data_dir: Path, models_dir: Path | None, device: str) -> None:
        self.data_dir, self.models_dir, self.device = Path(data_dir), Path(models_dir) if models_dir else None, device
        self._open: OrderedDict[str, object] = OrderedDict()
        self._detectors: OrderedDict[str, object] = OrderedDict()
        self._lock = threading.Lock()
        self._model_lock = threading.Lock()
        self._scan_lock = threading.Lock()
        self._scan: list[MediaInfo] = []
        self._scanned = -SCAN_SECONDS - 1.0

    # ---- Media -----------------------------------------------------------------------------------

    def _all(self) -> list[MediaInfo]:
        """The data folder's files and the added ones, scanned again when the last scan is older than SCAN_SECONDS."""
        with self._scan_lock:
            if time.monotonic() - self._scanned > SCAN_SECONDS:
                found = []
                if self.data_dir.is_dir():
                    for item in media_in(self.data_dir, GENERAL):
                        first, _, rest = item.name.partition("/")
                        project = first if rest else GENERAL
                        found.append(MediaInfo(item.id, item.name, item.path, project, item.kind))
                self._scan = found + added_media(self.data_dir)
                self._scanned = time.monotonic()
            return self._scan

    def forget_scan(self) -> None:
        """Scan again on the next listing, as after files are added."""
        with self._scan_lock:
            self._scanned = -SCAN_SECONDS - 1.0

    def media(self, project: str | None = None) -> dict[str, MediaInfo]:
        """Listed media by id; with a project, only its own."""
        return {m.id: m for m in self._all() if project is None or m.project == project}

    def info(self, media_id: str) -> MediaInfo:
        """A listed file. Raises HTTPException 404 for an unknown id."""
        item = self.media().get(media_id)
        if item is None:
            raise HTTPException(404, "unknown file")
        return item

    def create_project(self, name: str) -> str:
        """Make a new project's folder in the data folder and return its id (the folder name).

        Raises ValueError for a name that cannot be a folder name, and FileExistsError when a project
        folder of that name, in any mix of capitals, exists already.
        """
        name = check_project_name(name)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        taken = {p.name.lower() for p in self.data_dir.iterdir() if p.is_dir()}
        if name.lower() in taken:
            raise FileExistsError(f"A project called {name!r} exists already.")
        folder = self.data_dir / name
        if folder.resolve().parent != self.data_dir.resolve():  # a last guard: the folder sits right in the data folder
            raise ValueError("A project name cannot point outside Inferra's data folder.")
        folder.mkdir()
        return name

    def projects(self) -> list[dict]:
        """Every project that has a folder, a file or a model of its own, "general" first when it has files."""
        items, models = self._all(), self.models()
        found = {m.project for m in items}
        if self.data_dir.is_dir():
            found |= {p.name for p in self.data_dir.iterdir() if p.is_dir() and not p.name.startswith(".")}
        known = {u.lower() for u in found}
        found |= {u for spec in models for u in spec.projects if u not in known}  # a model's project with no folder yet
        if not found:
            found = {GENERAL}
        result = []
        for project in sorted(found, key=lambda u: (u != GENERAL, u.lower(), u)):  # "Bees" between "apples" and "demo"
            layout_path = self.data_dir / project / LAYOUT_FILE
            result.append({"id": project, "name": project_name(project), "files": sum(m.project == project for m in items),
                           "models": sum(spec.serves(project) for spec in models),
                           "layout": read_layout(layout_path) if layout_path.is_file() else {}})
        return result

    def source(self, media_id: str):
        """The opened file for an id, closing the oldest beyond OPEN_MEDIA. Raises HTTPException 404 or 422."""
        with self._lock:
            if media_id not in self._open:
                item = self.info(media_id)
                try:
                    self._open[media_id] = open_media(item.path)
                except FileNotFoundError:
                    raise HTTPException(404, f"{item.name} is no longer where it was") from None
                except ValueError as error:
                    raise HTTPException(422, str(error)) from None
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

    def marks(self, media_id: str) -> dict | None:
        """The marks of a picture or slide, or None; videos carry no marks yet."""
        item = self.info(media_id)
        path = sidecar(item.path, MARKS_SUFFIX)
        return read_marks(path) if item.kind != "video" and path.is_file() else None

    def case(self, media_id: str) -> dict:
        """The file's case file, or empty fields when it has none."""
        path = sidecar(self.info(media_id).path, CASE_SUFFIX)
        return read_case(path) if path.is_file() else NO_CASE

    # ---- Models ----------------------------------------------------------------------------------

    def models(self) -> list[ModelSpec]:
        return list_models(self.models_dir, added_models(self.data_dir))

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
