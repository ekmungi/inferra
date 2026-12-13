"""The projects, their media and annotation sets, and the loaded models, shared by the server's request threads.

Each project is a folder holding one format 2 project file (inferra.project_file), which may sit anywhere on
the computer. The list holds every folder in the data folder and the outside folders Inferra knows
(inferra.project_list); at start, format 1 projects move to format 2 (inferra.migration). A picture's human
annotations are in the project's annotation sets (inferra.annotation_sets), found by the picture's name. Only
the last few media opened are kept open, and each thumbnail is made once and kept in a hidden folder of the
data folder. Beside a file may sit its case file ("<file>.case.json": for each model, whether the file shaped it
and what its run used the file for); a project the project command made matches the case file's model keys to
Inferra's ids through its hand-over record (inferra.case_keys).
What the page does to projects is in inferra.project_actions.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from fastapi import HTTPException

from inferra import project_actions
from inferra.annotation_sets import SetIndex, find_set, index_set, new_set, read_document
from inferra.areas import Areas, described_areas, load_map
from inferra.case_files import CASE_SUFFIX, sidecar
from inferra.case_keys import key_map, translated
from inferra.file_lock import held
from inferra.json_files import read_json
from inferra.media import open_media
from inferra.migration import prepare_projects
from inferra.outputs import AREAS, classes_of
from inferra.plugins import ModelSpec, holds_model, list_models, load_detector
from inferra.project_actions import offered
from inferra.project_file import Project, SetEntry, read_project, with_set, write_project
from inferra.project_list import Listed, folder_key, list_projects, read_outside
from inferra.projects import is_path
from inferra.sources import Added, MediaInfo, added_models

log = logging.getLogger(__name__)

LOADED_MODELS = 4  # models kept in memory: one per pane
OPEN_MEDIA = 3  # the file on screen and the two opened before it stay open
THUMBNAIL_FOLDER = ".thumbnails"
# Whether a picture shaped a model, by training it or by choosing it (when training stopped, which round was kept):
# the only wordings a case file's "seen" may use
SEEN = ("seen", "not seen", "may have been seen")
# What a model's run used a picture for: the only wordings a case file's "used_as" may use
USED_AS = ("training", "validation", "test", "training or validation")
SCAN_SECONDS = 5.0  # how long one scan of the projects is reused; new files show up within this time
NO_CASE = {"note": "", "seen": {}, "used_as": {}}


def _read_json(path: Path) -> dict:
    """A small JSON file as a dict; {} when it is missing, unreadable or not an object."""
    try:
        raw = read_json(path, whole_text=True)
    except (OSError, ValueError):
        log.warning("could not read %s", path)
        return {}
    return raw if isinstance(raw, dict) else {}


def _wordings(raw: object, allowed: tuple[str, ...]) -> dict[str, str]:
    """{model id: wording} from a case file's object, keys cut to 80 characters in lowercase; unknown wordings and
    anything but an object are dropped."""
    found = raw if isinstance(raw, dict) else {}
    return {str(k)[:80].lower(): v for k, v in found.items() if isinstance(v, str) and v in allowed}


def read_case(path: Path) -> dict:
    """A case file's note, {model id: SEEN wording} and {model id: USED_AS wording}."""
    raw = _read_json(path)
    return {"note": str(raw.get("note", ""))[:400], "seen": _wordings(raw.get("seen"), SEEN),
            "used_as": _wordings(raw.get("used_as"), USED_AS)}


class Library:
    """The listed projects, their media and sets, and the loaded models, shared by the request threads."""

    def __init__(self, data_dir: Path, models_dir: Path | None, device: str,
                 clock: Callable[[], date] = date.today) -> None:
        """Hold the data and models folders, the device models load on, and the clock that dates new codes."""
        self.data_dir, self.models_dir, self.device = Path(data_dir), Path(models_dir) if models_dir else None, device
        self.clock = clock
        self._open: OrderedDict[str, object] = OrderedDict()
        self._detectors: OrderedDict[str, object] = OrderedDict()
        self._lock = threading.Lock()
        self._model_lock = threading.Lock()
        self._scan_lock = threading.Lock()
        # Held from reading a project file to writing it back, so two requests at once cannot lose a change;
        # another program, such as the project command, is kept out by the project folder's lock (changing)
        self._write_lock = threading.Lock()
        self._failures: dict[Path, str] = {}  # folders that could not be prepared or opened, with the reason
        self._pictures: dict = {}  # the picture each set file names, read again only when the file changes
        self._listed: list[Listed] = []
        self._scanned = -SCAN_SECONDS - 1.0

    def prepare(self) -> None:
        """Prepare the projects at start: finish interrupted moves, move format 1 projects to format 2 and give
        plain data-folder folders a project file (inferra.migration). Folders that fail are listed with why."""
        specs = list_models(self.models_dir, added_models(self.data_dir))  # not models(), which scans the projects
        self._failures = prepare_projects(self.data_dir, specs, self.clock())
        self.forget_scan()

    # ---- Projects --------------------------------------------------------------------------------

    def _all(self) -> list[Listed]:
        """Every listed project, scanned again when the last scan is older than SCAN_SECONDS."""
        with self._scan_lock:
            if time.monotonic() - self._scanned > SCAN_SECONDS:
                self._listed = list_projects(self.data_dir, read_outside(self.data_dir), self._failures, self._pictures)
                self._scanned = time.monotonic()
            return self._listed

    def listed(self) -> list[Listed]:
        """Every listed project with its media, sets and problems."""
        return list(self._all())

    def listing(self, project_id: str | None) -> Listed:
        """A listed project. Raises HTTPException 404 when no listed project has that id."""
        found = next((x for x in self._all() if x.project.id == project_id), None)
        if found is None:
            raise HTTPException(404, "There is no such project.")
        return found

    def project(self, project_id: str | None) -> Project:
        """A listed project as its file describes it. Raises HTTPException 404 for an unknown id."""
        return self.listing(project_id).project

    def forget_scan(self) -> None:
        """Scan again on the next listing, as after files are added or a project file is written."""
        with self._scan_lock:
            self._scanned = -SCAN_SECONDS - 1.0

    def record_failure(self, folder: Path, reason: str | None) -> None:
        """Remember why a folder could not be opened, so the list shows it with the reason; None forgets it."""
        rest = {k: v for k, v in self._failures.items() if folder_key(k) != folder_key(folder)}
        self._failures = {**rest, Path(folder): reason} if reason else rest
        self.forget_scan()

    def projects(self) -> list[dict]:
        """The projects for the page, in name order whatever the capitals ("Bees" between "apples" and "Demo")."""
        specs = self.models()
        described = [project_actions.describe(x, specs, self.models_dir) for x in self._all()]
        return sorted(described, key=lambda p: (p["name"].casefold(), p["name"], p["id"]))

    def create_project(self, name: str, parent: Path | None = None, note: str = "", mpp: float | None = None,
                       models: list[str] = ()) -> str:
        """Make a new project and return its code (inferra.project_actions.create)."""
        return project_actions.create(self, name, parent, note=note, mpp=mpp, models=models)

    def open_project(self, folder: Path) -> str:
        """List a project folder from anywhere and return its id (inferra.project_actions.open_folder)."""
        return project_actions.open_folder(self, folder)

    def close_project(self, project_id: str) -> None:
        """Take a project off the list (inferra.project_actions.close)."""
        project_actions.close(self, project_id)

    @contextmanager
    def changing(self, project_id: str) -> Iterator[Project]:
        """Hold a project for a change: yield it as its file reads on disk now, under both locks.

        The in-process lock keeps out this app's other requests, and the project folder's lock keeps out
        another program, so the file is changed as it is now, not as the last scan saw it. Raises
        HTTPException 404 for an unknown id, LockTimeout when another program holds the project too long, and
        ValueError when the file cannot be read now or names another project.
        """
        with self._write_lock:
            listed = self.listing(project_id).project
            with held(listed.folder, listed.name):
                project = read_project(listed.folder)
                if project.error:
                    raise ValueError(f"{listed.name}: {project.error}")
                if project.id != project_id:
                    raise ValueError(f"{listed.name}: the project file changed on disk. Try again.")
                yield project

    def save_settings(self, project_id: str, name: str, note: str, mpp: float | None, models: list[str],
                      shown_models: list[str] | None = None) -> None:
        """Store a project's settings (inferra.project_actions.save_settings)."""
        project_actions.save_settings(self, project_id, name, note, mpp, models, shown_models)

    def add_files(self, project_id: str, paths: list[Path]) -> Added:
        """Add files and folders to a project (inferra.project_actions.add_files)."""
        return project_actions.add_files(self, project_id, paths)

    def add_model_to(self, project_id: str, folder: Path) -> None:
        """Offer a model folder in a project (inferra.project_actions.add_model)."""
        project_actions.add_model(self, project_id, folder)

    def release(self, media_ids: set[str]) -> None:
        """Close these media and unload the models no listed project offers; a run using them keeps its own."""
        with self._lock:
            for media_id in [k for k in self._open if k in media_ids]:
                self._open.pop(media_id)
        specs = self.models()
        keep = {model_id for x in self._all() for model_id in offered(x.project, specs)}
        with self._model_lock:
            for model_id in [k for k in self._detectors if k not in keep]:
                self._detectors.pop(model_id)

    # ---- Media -----------------------------------------------------------------------------------

    def media(self, project: str | None = None) -> dict[str, MediaInfo]:
        """Listed media by id; with a project, only its own."""
        return {m.id: m for x in self._all() for m in x.media if project is None or m.project == project}

    def info(self, media_id: str) -> MediaInfo:
        """A listed file. Raises HTTPException 404 for an unknown id."""
        item = self.media().get(media_id)
        if item is None:
            raise HTTPException(404, "unknown file")
        return item

    def source(self, media_id: str):
        """The opened file for an id, closing the oldest beyond OPEN_MEDIA. Raises HTTPException 404 or 422.

        A picture that does not say its resolution takes the one its project's file gives.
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
                    opened.mpp = next((x.project.mpp for x in self._all() if x.project.id == item.project), None)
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

    def keys_for(self, project_id: str | None) -> dict[str, str]:
        """{case file key: Inferra's model id} for a project the project command made; {} for any other project."""
        project = next((x.project for x in self._all() if x.project.id == project_id), None)
        if project is None or project.handover is None:
            return {}
        return key_map(project, self.models())

    def case(self, media_id: str, keys: dict[str, str] | None = None) -> dict:
        """The file's case file, or empty fields when it has none, with its model keys matched to Inferra's ids
        through keys, which are found from the file's project when not given."""
        item = self.info(media_id)
        path = sidecar(item.path, CASE_SUFFIX)
        case = read_case(path) if path.is_file() else NO_CASE
        keys = self.keys_for(item.project) if keys is None else keys
        return translated(case, keys) if keys else case

    # ---- Annotation sets -------------------------------------------------------------------------

    def _holding(self, media_id: str) -> list[tuple[SetIndex, Path]]:
        """Each shown human set of the picture's project that holds the picture, with the picture's file in it;
        none for a video, which carries no annotations yet. A model's stored answers are not a human set
        (inferra.label_results)."""
        item = self.info(media_id)
        if item.kind == "video":
            return []
        listed = self.listing(item.project)
        return [(index, path) for index in listed.sets
                if not index.entry.answers_of and (path := index.file_for(item.name)) is not None]

    def annotations(self, media_id: str) -> list[dict]:
        """The picture's annotations in every human set that holds it: {"id", "label", "shape", "note", "distance",
        "marks", "labels", "outputs", "areas"} each, in the order the project lists its sets. labels are the
        picture's labels by output name, outputs what the set declares, and areas what the page needs of each of
        the picture's areas files (inferra.areas.describe). A file that cannot be read is left out."""
        found = []
        for index, path in self._holding(media_id):
            document = read_document(path)
            if document is not None:
                found.append({"id": index.id, "label": index.entry.label, "shape": index.entry.shape,
                              "note": document["note"], "distance": document["distance"], "marks": document["marks"],
                              "labels": document["labels"],
                              "outputs": [output.to_json() for output in index.entry.outputs],
                              "areas": described_areas(path, document)})
        return found

    def areas_of(self, media_id: str, set_id: str, name: str) -> Areas | None:
        """A picture's areas called name in one listed set, a human set or a model's stored answers: the map, the
        picture pixels it covers and its classes; None when the set holds none or the file cannot be read. A
        set that does not declare the output's classes gets "class 1", "class 2" and so on."""
        item = self.info(media_id)
        if item.kind == "video":
            return None
        index = next((s for s in self.listing(item.project).sets if s.id == set_id), None)
        path = index.file_for(item.name) if index is not None else None
        document = read_document(path) if path is not None else None
        named = document["areas"].get(name) if document is not None else None
        if named is None:
            return None
        try:
            array = load_map(path.parent / named["file"])
        except ValueError as error:
            log.warning("%s", error)
            return None
        declared = classes_of(index.entry.outputs, name, AREAS)
        classes = declared or tuple(f"class {n}" for n in range(1, int(array.max()) + 1))
        height, width = array.shape[:2]
        return Areas(array, (0.0, 0.0, width * named["scale"], height * named["scale"]), classes, named=bool(declared))

    def marks(self, media_id: str, set_id: str | None = None) -> dict | None:
        """A picture's annotations, {"note", "distance", "marks", "labels", "areas"}, in the set with set_id, or
        in the first set that holds it; None when there are none."""
        for found in self.annotations(media_id):
            if set_id is None or found["id"] == set_id:
                return {"note": found["note"], "distance": found["distance"], "marks": found["marks"],
                        "labels": found["labels"], "areas": found["areas"]}
        return None

    def is_marked(self, media_id: str) -> bool:
        """Whether any shown set of the picture's project holds annotations for it."""
        return bool(self._holding(media_id))

    def set_for(self, project_id: str, label: str) -> SetIndex | None:
        """The project's internal set with a label, whatever its capitals, as it is on disk now; or None."""
        project = self.project(project_id)
        entry = find_set(project, label)
        return index_set(project, "internal", entry, self._pictures) if entry else None

    def add_set(self, project_id: str, label: str, format: str, made_from) -> SetIndex:
        """Make a new internal set: its folder, and its entry in the project file. Raises ValueError for a label
        or format that cannot be one, or a project file that cannot be written."""
        with self.changing(project_id) as project:
            entry = new_set(project, label, format, made_from)
            updated = with_set(project, entry)
            write_project(updated)
        self.forget_scan()
        return index_set(updated, "internal", entry, self._pictures)

    def update_set(self, project_id: str, entry: SetEntry) -> None:
        """Store a changed internal set entry, such as its classes, in the project file."""
        with self.changing(project_id) as project:
            write_project(with_set(project, entry))
        self.forget_scan()

    # ---- Models ----------------------------------------------------------------------------------

    def models(self) -> list[ModelSpec]:
        """Every model: the examples, the models folder's, the added ones and those the projects name by path."""
        named = [Path(m) for x in self._all() for m in x.project.models if is_path(m) and holds_model(Path(m))]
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
        """Whether a model is in memory now."""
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
