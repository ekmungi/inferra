"""What the page's add buttons add: folders and files of media, and model folders, used where they are.

Nothing is copied. Media added to a project are listed in its project.json (inferra.projects); added model
folders are listed in the data folder's hidden file .sources.json, so they survive a restart. Inferra 0.1
also listed added media there, which inferra.migration moves into the project files. The paths come from the standard file dialog, which the server opens on its own
computer (inferra.dialog); the page only asks for the dialog and never sends a path.
"""

from __future__ import annotations

import hashlib
import json
import logging
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

from inferra.media import SUFFIXES, kind_of
from inferra.plugins import MODEL_FILE, read_spec

log = logging.getLogger(__name__)

SOURCES_FILE = ".sources.json"  # hidden, so the data folder's own scan skips it
DIALOG_SECONDS = 600  # how long the dialog may stay open before the request gives up
_dialog_lock = threading.Lock()  # one dialog at a time


class DialogBusy(RuntimeError):
    """A dialog is already open."""


@dataclass(frozen=True)
class MediaInfo:
    """A picture, slide or video that Inferra lists; it is opened only when it is used."""

    id: str
    name: str  # as the side panel shows it, such as "holiday/clip.mp4"
    path: Path
    project: str
    kind: str


@dataclass(frozen=True)
class Added:
    """What adding paths did: how many items are new, and each refused path with the reason."""

    added: int
    refused: list[str] = field(default_factory=list)


def media_id(path: Path) -> str:
    """A short id that stays the same for the same file between starts."""
    return hashlib.sha1(Path(path).resolve().as_posix().lower().encode()).hexdigest()[:12]


def read_sources(data_dir: Path) -> dict:
    """The added paths, {"media": [{"project", "path"}], "models": [path]}; an unreadable file reads as empty."""
    path = Path(data_dir) / SOURCES_FILE
    empty = {"media": [], "models": []}
    if not path.is_file():
        return empty
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        media = []
        for entry in raw.get("media", []):
            project = entry["project"] if "project" in entry else entry["use_case"]  # the name Inferra 0.1 wrote
            media.append({"project": str(project), "path": str(entry["path"])})
        return {"media": media, "models": [str(p) for p in raw.get("models", [])]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        log.warning("cannot read %s, so nothing added is listed: %s", path, error)
        return empty


def _write_sources(data_dir: Path, sources: dict) -> None:
    target = Path(data_dir) / SOURCES_FILE
    partial = target.with_name(SOURCES_FILE + ".part")
    partial.write_text(json.dumps(sources, indent=2), encoding="utf-8")
    partial.replace(target)  # a reader never sees half a file


def media_in(folder: Path, project: str, prefix: str = "") -> list[MediaInfo]:
    """Every file Inferra opens under a folder, hidden folders skipped, sorted by name."""
    found = []
    for path in sorted(Path(folder).rglob("*")):
        relative = path.relative_to(folder).as_posix()
        if relative.startswith(".") or "/." in relative or not path.is_file() or path.suffix.lower() not in SUFFIXES:
            continue
        found.append(MediaInfo(id=media_id(path), name=prefix + relative, path=path, project=project, kind=kind_of(path)))
    return found


def added_models(data_dir: Path) -> list[Path]:
    """The added model folders that still exist."""
    return [Path(p) for p in read_sources(data_dir)["models"] if (Path(p) / MODEL_FILE).is_file()]


def refusal(path: Path, project_folder: Path) -> str | None:
    """Why a media path cannot be added to a project, or None when it can."""
    if not path.is_absolute():
        return f"{path}: not a full path"
    if not path.exists():
        return f"{path}: not found"
    if path.is_file() and kind_of(path) is None:
        return f"{path.name}: not a picture, slide or video Inferra can open"
    if path.resolve().is_relative_to(Path(project_folder).resolve()):
        return f"{path.name}: already in the project's folder"
    return None


def add_model(data_dir: Path, folder: Path) -> Added:
    """Add a model folder, which must hold a valid model.json; returns 1 when it is new."""
    folder = Path(folder)
    if not folder.is_absolute() or not folder.is_dir():
        return Added(0, [f"{folder}: not a folder"])
    if not (folder / MODEL_FILE).is_file():
        return Added(0, [f"{folder.name}: holds no {MODEL_FILE}, so it is not a model folder"])
    try:
        read_spec(folder.name, folder)
    except (ValueError, KeyError, TypeError, OSError) as error:
        return Added(0, [f"{folder.name}: model.json is not valid: {error}"])
    sources = read_sources(data_dir)
    path = str(folder.resolve())
    if path in sources["models"]:
        return Added(0, [])
    _write_sources(data_dir, {**sources, "models": sources["models"] + [path]})
    return Added(1, [])


def choose_paths(kind: str) -> list[Path]:
    """Open the standard dialog ("folder", "files" or "model") in its own process; [] when it is cancelled.

    Raises DialogBusy when a dialog is already open and RuntimeError when the dialog cannot open.
    """
    if not _dialog_lock.acquire(blocking=False):
        raise DialogBusy("A dialog is already open. Look for it behind the browser.")
    try:
        done = subprocess.run(
            [sys.executable, "-m", "inferra.dialog", kind], capture_output=True, text=True, timeout=DIALOG_SECONDS
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("The dialog was open too long and was closed. Press the button again.") from None
    finally:
        _dialog_lock.release()
    if done.returncode != 0:
        log.error("the dialog failed: %s", done.stderr.strip())
        raise RuntimeError("The dialog could not open on this computer.")
    return [Path(p) for p in json.loads(done.stdout or "[]")]
