"""Project files: each project is a folder that holds project.json, which names everything the project uses.

project.json holds the project's name, a note, the resolution its pictures share, the pictures, videos,
slides and folders it uses from elsewhere on the computer (by full path), the models it offers (by id, or
by the full path of a model folder kept elsewhere) and the pane layout its first file opens with:

    {"format": 1, "name": "Viral plaques", "note": "", "mpp": null, "files": ["D:/plates"],
     "models": ["plaque-counter"], "layout": {"panes": 1, "line_up": ["plaque-counter"]}}

The files inside the project folder belong to the project without being listed. A project folder may sit
anywhere on the computer. The open projects are listed in the data folder's hidden file .projects.json,
so a restart opens the same ones; closing a project only takes it off that list.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from inferra.media import kind_of
from inferra.sources import MediaInfo, media_id, media_in

log = logging.getLogger(__name__)

PROJECT_FILE = "project.json"
OPEN_FILE = ".projects.json"  # hidden, so the data folder's scan skips it
LAYOUT_FILE = "layout.json"  # where Inferra 0.1 kept a project's layout; read once, when the project moves over
FORMAT = 1  # the version of project.json; a later Inferra that changes its fields raises it
LAYOUTS = (1, 2, 4)
NOTE_MAX = 400
ENTRIES_MAX = 500  # files and models a project may list; far more than a person adds by hand
PROJECT_NAME_MAX = 60
FORBIDDEN_IN_NAME = set('<>:"/\\|?*')  # characters a folder name cannot hold on every system
RESERVED_NAMES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


@dataclass(frozen=True)
class Project:
    """A project as its project.json describes it. Its id is its folder's name."""

    folder: Path
    name: str
    note: str = ""
    mpp: float | None = None  # µm per pixel for the pictures that do not say their own
    files: tuple[str, ...] = ()  # full paths of files and folders kept outside the project folder
    models: tuple[str, ...] = ()  # model ids, or full paths of model folders kept elsewhere
    layout: dict = field(default_factory=dict)
    error: str = ""  # why project.json could not be read; such a project is shown but never written

    @property
    def id(self) -> str:
        return self.folder.name

    def to_json(self) -> dict:
        """The fields project.json stores."""
        return {"format": FORMAT, "name": self.name, "note": self.note, "mpp": self.mpp, "files": list(self.files),
                "models": list(self.models), "layout": self.layout}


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


def project_name(folder_name: str) -> str:
    """How a folder name reads as a project name: "car-tracking" becomes "Car tracking"."""
    words = re.sub(r"[-_]+", " ", folder_name).strip()
    return words[:1].upper() + words[1:] if words else folder_name


def clean_layout(raw: object) -> dict:
    """A layout keeping only well-formed fields: panes (1, 2 or 4) and line_up (model ids or "marks")."""
    raw, layout = raw if isinstance(raw, dict) else {}, {}
    if raw.get("panes") in LAYOUTS:
        layout["panes"] = raw["panes"]
    if isinstance(raw.get("line_up"), list):
        layout["line_up"] = [str(m)[:80].lower() for m in raw["line_up"]][: LAYOUTS[-1]]
    return layout


def _strings(raw: object, limit: int = ENTRIES_MAX) -> tuple[str, ...]:
    """The non-empty strings of a list, in order and each once; anything else reads as empty."""
    if not isinstance(raw, list):
        return ()
    return tuple(dict.fromkeys(str(v).strip() for v in raw if isinstance(v, str) and v.strip()))[:limit]


def _mpp(raw: object) -> float | None:
    return float(raw) if isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw > 0 else None


def read_project(folder: Path) -> Project:
    """The project in a folder. A folder without project.json reads as an empty project named after the folder;
    a damaged project.json reads as an empty project whose error says why, so it is shown and never overwritten."""
    folder = Path(folder)
    path = folder / PROJECT_FILE
    if not path.is_file():
        return Project(folder, project_name(folder.name))
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("it does not hold a JSON object")
    except (OSError, ValueError) as error:
        log.warning("cannot read %s: %s", path, error)
        return Project(folder, project_name(folder.name), error=f"{PROJECT_FILE} cannot be read: {error}")
    name = str(raw.get("name") or "").strip()[:PROJECT_NAME_MAX] or project_name(folder.name)
    return Project(folder, name, note=str(raw.get("note") or "")[:NOTE_MAX], mpp=_mpp(raw.get("mpp")),
                   files=_strings(raw.get("files")), models=tuple(m if is_path(m) else m.lower() for m in _strings(raw.get("models"))),
                   layout=clean_layout(raw.get("layout")))


def is_path(entry: str) -> bool:
    """Whether a models entry is a model folder's full path rather than a model id."""
    return Path(entry).is_absolute()


def write_project(project: Project) -> None:
    """Store a project's project.json; a reader never sees half a file. Raises ValueError for a damaged one."""
    if project.error:
        raise ValueError(f"{project.name}: {project.error} Repair or delete the file first.")
    target = project.folder / PROJECT_FILE
    partial = target.with_name(PROJECT_FILE + ".part")
    partial.write_text(json.dumps(project.to_json(), indent=2), encoding="utf-8")
    partial.replace(target)


def project_media(project: Project) -> list[MediaInfo]:
    """Every file a project uses: those in its folder, named from it, then those it lists, each once."""
    found = media_in(project.folder, project.id)
    seen = {m.id for m in found}
    for entry in project.files:
        path = Path(entry)
        if path.is_file():
            items = [MediaInfo(media_id(path), path.name, path, project.id, kind_of(path))] if kind_of(path) else []
        elif path.is_dir():
            items = media_in(path, project.id, prefix=f"{path.name}/")
        else:
            items = []  # moved or deleted since it was added
        for item in items:
            if item.id not in seen:
                seen.add(item.id)
                found.append(item)
    return found


def model_folders(project: Project) -> list[Path]:
    """The model folders a project names by full path, which may sit anywhere on the computer."""
    return [Path(m) for m in project.models if is_path(m)]


def read_open(data_dir: Path) -> list[Path] | None:
    """The open projects' folders, or None before Inferra first wrote the list."""
    path = Path(data_dir) / OPEN_FILE
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return [Path(p) for p in _strings(raw.get("open"))]
    except (OSError, ValueError, AttributeError) as error:
        log.warning("cannot read %s, so the projects in the data folder are opened: %s", path, error)
        return None


def write_open(data_dir: Path, folders: list[Path]) -> None:
    """Store the open projects' folders, each once, in order."""
    target = Path(data_dir) / OPEN_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    paths = list(dict.fromkeys(str(Path(f).resolve()) for f in folders))
    partial = target.with_name(OPEN_FILE + ".part")
    partial.write_text(json.dumps({"open": paths}, indent=2), encoding="utf-8")
    partial.replace(target)


def folders_in(data_dir: Path) -> list[Path]:
    """The project folders inside the data folder: every folder not hidden, in name order."""
    data_dir = Path(data_dir)
    if not data_dir.is_dir():
        return []
    return sorted((p for p in data_dir.iterdir() if p.is_dir() and not p.name.startswith(".")), key=lambda p: p.name.lower())


def with_files(project: Project, paths: list[str]) -> Project:
    """The project with more files and folders listed, each once."""
    return replace(project, files=tuple(dict.fromkeys([*project.files, *paths]))[:ENTRIES_MAX])


def with_models(project: Project, entries: list[str]) -> Project:
    """The project with more models listed, each once."""
    return replace(project, models=tuple(dict.fromkeys([*project.models, *entries]))[:ENTRIES_MAX])
