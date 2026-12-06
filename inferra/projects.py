"""Format 1 project files, kept so that Inferra can move them to format 2, and the name rules both formats share.

Inferra 0.2 wrote project.json into each project folder: the project's name, a note, the resolution its
pictures share, the pictures, videos, slides and folders it used from elsewhere (by full path), the models it
offered (by id, or by the full path of a model folder kept elsewhere) and the pane layout:

    {"format": 1, "name": "Viral plaques", "note": "", "mpp": null, "files": ["D:/plates"],
     "models": ["plaque-counter"], "layout": {"panes": 1, "line_up": ["plaque-counter"]}}

Inferra now reads project.json only to move the project to format 2 (inferra.move_v1), which keeps it as
project.json.v1. The format 2 file is inferra.project_file.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from inferra.safe_write import write_text_safely

log = logging.getLogger(__name__)

PROJECT_FILE = "project.json"
MARKS_FOLDER = "marks"  # inside a project folder: the marks of pictures kept elsewhere, by name and media id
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
    write_text_safely(target, json.dumps(project.to_json(), indent=2))


def folders_in(data_dir: Path) -> list[Path]:
    """The project folders inside the data folder: every folder not hidden, in name order."""
    data_dir = Path(data_dir)
    if not data_dir.is_dir():
        return []
    return sorted((p for p in data_dir.iterdir() if p.is_dir() and not p.name.startswith(".")), key=lambda p: p.name.lower())
