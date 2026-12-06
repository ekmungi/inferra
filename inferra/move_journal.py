"""Putting back a move of a format 1 project that was interrupted, from the journal it left in the folder.

The journal (.inferra-move.json) names every rename, the marks files that gained a picture name, the copies,
the folders made and the project file, relative to the project folder. Each step still in place is undone,
last first. A move that had finished, and only missed removing its journal, is kept.
"""

from __future__ import annotations

import json
import logging
from functools import partial
from pathlib import Path

from inferra.move_files import MoveFailed, drop_journal, rename_new, why, without_picture
from inferra.move_plan import JOURNAL, V1_SUFFIX
from inferra.project_file import code_of, internal_path
from inferra.projects import PROJECT_FILE
from inferra.safe_write import PART, write_file_safely

log = logging.getLogger(__name__)


def _read_journal(folder: Path) -> dict:
    """The journal's record with every path checked to lie in the project folder. Raises MoveFailed, keeping the
    journal, when it cannot be read."""
    path = folder / JOURNAL
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        name = raw["project_file"]
        if code_of(Path(name)) is None or Path(name).name != name:
            raise ValueError(f"{name!r} is not a project file name")
        inside = partial(internal_path, folder)
        return {"moves": [(inside(a), inside(b)) for a, b in raw["moves"]],
                "marks": [(inside(a), str(picture)) for a, picture in raw["marks"]],
                "copies": [inside(a) for a in raw["copies"]], "made": [inside(a) for a in raw["made"]],
                "project_file": folder / name}
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        log.error("cannot read %s: %s", path, error)
        raise MoveFailed(f"The record of an unfinished move in {folder.name} cannot be read ({error}), so Inferra "
                         f"leaves the folder as it is. Put the files back by hand, then delete {JOURNAL}.") from error


def _finished(folder: Path, record: dict) -> bool:
    """Whether the move had done every step: its last step renames project.json to project.json.v1."""
    return (record["project_file"].is_file() and (folder / (PROJECT_FILE + V1_SUFFIX)).is_file()
            and not (folder / PROJECT_FILE).exists())


def _strip(path: Path, picture: str) -> None:
    """Take the picture name the move added out of a marks file again, when it holds it."""
    text = without_picture(path.read_bytes().decode("utf-8"), picture)
    if text is not None:
        write_file_safely(path, text.encode("utf-8"))


def _attempt(stuck: list[str], label: str, action, *args) -> None:
    """Run one action of putting back; when it fails, add the label and the reason to stuck and go on."""
    try:
        action(*args)
    except (OSError, ValueError) as error:
        stuck.append(f"{label}: {why(error)}")


def _is_empty(folder: Path) -> bool:
    """Whether a folder exists and holds nothing."""
    try:
        return folder.is_dir() and not any(folder.iterdir())
    except OSError:
        return False


def _put_back(record: dict) -> list[str]:
    """Undo every step the journal records that is still in place, last first; returns those that failed."""
    stuck: list[str] = []
    project_file = record["project_file"]
    for written in (project_file, *(target for target, _ in record["marks"]), *record["copies"]):
        temporary = written.with_name(written.name + PART)  # left by a write that was cut off
        if temporary.exists():
            _attempt(stuck, f"removing {temporary.name}", temporary.unlink)
    if project_file.is_file():
        _attempt(stuck, f"removing {project_file.name}", project_file.unlink)
    source_of = {target: source for source, target in record["moves"]}
    for target, picture in record["marks"]:
        # the file may have gone back already while its picture name could not be taken out
        path = target if target.is_file() else source_of.get(target)
        if path is not None and path.is_file():
            _attempt(stuck, f"taking the picture name out of {path.name}", _strip, path, picture)
    for target in record["copies"]:
        if target.is_file():
            _attempt(stuck, f"removing the copy {target.name}", target.unlink)
    for source, target in reversed(record["moves"]):
        if target.exists() and not source.exists():
            _attempt(stuck, f"moving {target.name} back to {source.name}", rename_new, target, source)
    for made in reversed(record["made"]):
        if _is_empty(made):
            _attempt(stuck, f"removing the folder {made.name}", made.rmdir)
    return stuck


def undo_journal(folder: Path) -> bool:
    """Put back a move of folder that was interrupted, from its journal, and remove the journal.

    Returns True when it put a move back, and False when the folder holds no journal or the move had finished
    (its journal is then removed). Raises MoveFailed, keeping the journal, when the journal cannot be read or a
    file cannot be put back; the next start tries again.
    """
    folder = Path(folder)
    temporary = folder / (JOURNAL + PART)  # a journal whose writing was cut off, before any step was taken
    if temporary.is_file():
        temporary.unlink()
    if not (folder / JOURNAL).is_file():
        return False
    record = _read_journal(folder)
    if _finished(folder, record):
        drop_journal(folder)
        return False
    stuck = _put_back(record)
    if stuck:
        log.error("could not put back the interrupted move of %s: %s", folder, "; ".join(stuck))
        raise MoveFailed(f"Inferra could not put back every file of the unfinished move of {folder.name} to the new "
                         f"layout. It tries again at the next start.", tuple(stuck))
    drop_journal(folder)
    log.info("put back the unfinished move of %s to the new layout", folder)
    return True
