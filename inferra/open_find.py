"""What `inferra open <what>` is asked to show: a hand-over folder, a folder that holds hand-over folders, a project's
folder, or a project's id or name (docs/export-contract.md, section 8). This part reads the disk only; it starts and
writes nothing.

A hand-over folder sits at `<artifacts>/exports/inferra/` or `<artifacts>/exports/<target>/inferra/` in the usual
layout, and holds manifest.json once its export is complete; the exporter writes the manifest last, so a folder
without it is being rebuilt, or its rebuild stopped.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

from inferra.handover_read import MANIFEST
from inferra.json_files import read_json
from inferra.project_file import Project
from inferra.project_list import folder_key, list_projects, read_outside

HANDOVER = "inferra"  # the name of a hand-over folder in the exporter's layout
EXPORTS = "exports"  # the folder that holds the hand-over folders


class Stopped(Exception):
    """The command stops with an answer the caller can act on: the outcome word, the reason in plain words, and the
    answer's other fields."""

    def __init__(self, outcome: str, reason: str, **fields):
        super().__init__(reason)
        self.outcome, self.reason, self.fields = outcome, reason, fields

    def answer(self) -> dict:
        """The answer as the command prints it."""
        return {"ok": False, "outcome": self.outcome, "reason": self.reason, **self.fields}


def is_handover(folder: Path) -> bool:
    """Whether a folder is a hand-over folder: its manifest.json reads as a JSON object with "folder_format"."""
    try:
        manifest = read_json(Path(folder) / MANIFEST)
    except (OSError, ValueError):
        return False
    return isinstance(manifest, dict) and "folder_format" in manifest


def _named(path: Path, name: str) -> bool:
    """Whether a path's last part is name, whatever its capitals."""
    return path.name.casefold() == name


def _candidates(folder: Path) -> list[tuple[Path, str]]:
    """The hand-over folders a folder holds, ready or not, with each one's target ("" for exports/inferra)."""
    exports = next((p for p in folder.iterdir() if p.is_dir() and _named(p, EXPORTS)), None) if folder.is_dir() else None
    if exports is None:
        return []
    found = []
    for child in sorted(exports.iterdir(), key=lambda p: p.name.casefold()):
        if not child.is_dir():
            continue
        if _named(child, HANDOVER):
            found.append((child, ""))
            continue
        inner = next((p for p in child.iterdir() if p.is_dir() and _named(p, HANDOVER)), None)
        if inner is not None:
            found.append((inner, child.name))
    return found


def _not_ready(folder: Path) -> Stopped:
    """The answer for a hand-over folder without its manifest."""
    return Stopped("export_not_ready", f"{folder} holds no {MANIFEST}: its export is being rebuilt, a rebuild "
                   "stopped, or the exporter refused the last export. Export the project again.", folder=str(folder))


def _from_exports(folder: Path) -> Path | None:
    """The one ready hand-over folder a folder holds; None when it holds none. Raises Stopped when the one it holds is
    not ready, or when it holds several."""
    found = _candidates(folder)
    if not found:
        return None
    if len(found) > 1:
        choices = [{"folder": str(p), "target": target, "ready": is_handover(p)} for p, target in found]
        raise Stopped("needs_choice", f"{folder} holds {len(found)} hand-over folders; say which one to open.",
                      choices=choices)
    (only, _), = found
    if not is_handover(only):
        raise _not_ready(only)
    return only


def listed(data_dir: Path) -> list[Project]:
    """The projects Inferra lists for a data folder, read from disk with the app's own code, without those it
    shows with an error."""
    return [x.project for x in list_projects(Path(data_dir), read_outside(data_dir), {}, {}) if not x.project.error]


def _folded(text: str) -> str:
    """A name as names are compared: one Unicode form, capitals ignored."""
    return unicodedata.normalize("NFC", text).casefold()


def _by_text(text: str, projects: list[Project], data_dir: Path) -> Project:
    """The project whose id is the text, else whose name is it, else whose name holds it. Raises Stopped."""
    for match in ([p for p in projects if p.id == text],
                  [p for p in projects if _folded(p.name) == _folded(text)],
                  [p for p in projects if _folded(text) in _folded(p.name)]):
        if len(match) == 1:
            return match[0]
        if match:
            raise Stopped("needs_choice", f'{len(match)} projects match "{text}"; say which one to open.',
                          choices=[{"project": p.id, "name": p.name, "folder": str(p.folder)} for p in match])
    raise Stopped("not_found", f'Inferra lists no project called "{text}" in {data_dir}.', data=str(data_dir),
                  names=[p.name for p in projects])


def find(what: str, projects: list[Project], data_dir: Path) -> tuple[str, Path | Project]:
    """What the command is asked to show, tried in the contract's order: ("handover", folder) or ("project",
    project). Raises Stopped for a choice to make, an export that is not ready, or nothing found."""
    path = Path(what)
    if not path.is_dir():
        return "project", _by_text(what, projects, data_dir)
    if is_handover(path):
        return "handover", path.resolve()
    ready = _from_exports(path)
    if ready is not None:
        return "handover", ready.resolve()
    own = next((p for p in projects if folder_key(p.folder) == folder_key(path)), None)
    if own is not None:
        return "project", own
    if _named(path, HANDOVER) and (_named(path.resolve().parent, EXPORTS) or _named(path.resolve().parent.parent, EXPORTS)):
        raise _not_ready(path.resolve())
    raise Stopped("not_found", f"{path.resolve()} is not a hand-over folder, a folder that holds hand-over folders, or "
                  f"the folder of a project Inferra lists in {data_dir}.", data=str(data_dir),
                  names=[p.name for p in projects])
