"""Carrying out the move of a format 1 project to format 2, once, and putting every file back when a step fails.

The move follows its plan (inferra.move_plan) in small steps: make the folders, move the pictures and their
sidecars, move the marks files into the human set and add their picture's name, copy the marks of outside
pictures, write the format 2 file, and rename project.json to project.json.v1. Nothing is deleted.

Before the first step a journal (.inferra-move.json) records the steps, with paths relative to the project
folder. When a step fails, every step done so far is undone in reverse order and the journal is removed. A
step that cannot be undone keeps the journal, and the next start puts the folder back from it (undo_journal).
"""

from __future__ import annotations

import errno
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

# The steps look these names up in this module when they run, so a test can stand in for a disk that refuses.
from inferra.move_files import PART, MoveFailed, with_picture
from inferra.move_files import drop_journal as _drop_journal
from inferra.move_files import rename_new as _rename
from inferra.move_files import why as _why
from inferra.move_files import write_whole as _write_bytes
from inferra.move_journal import undo_journal
from inferra.move_plan import JOURNAL, V1_SUFFIX, MovePlan, MoveRefused, plan_move
from inferra.project_file import Project, file_name, write_project
from inferra.projects import PROJECT_FILE

__all__ = ["JOURNAL", "MoveFailed", "MoveRefused", "move_project", "undo_journal"]

log = logging.getLogger(__name__)


def _shown(root: Path, path: Path) -> str:
    """A path as a message names it: relative to the project folder when it is inside it."""
    path = Path(path)
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)


@dataclass(frozen=True)
class MakeFolder:
    """Make a folder; undone only while it is empty."""

    root: Path
    path: Path

    def apply(self) -> None:
        """Make the folder, which must not exist yet."""
        self.path.mkdir()

    def undo(self) -> None:
        """Remove the folder, which works only while it is empty."""
        self.path.rmdir()

    def describe(self) -> str:
        """The step in a few words."""
        return f"making the folder {_shown(self.root, self.path)}"


@dataclass(frozen=True)
class MoveFile:
    """Rename a file or folder; undone by renaming it back."""

    root: Path
    source: Path
    target: Path

    def apply(self) -> None:
        """Move source to target."""
        _rename(self.source, self.target)

    def undo(self) -> None:
        """Move target back to source."""
        _rename(self.target, self.source)

    def describe(self) -> str:
        """The step in a few words."""
        return f"moving {_shown(self.root, self.source)} to {_shown(self.root, self.target)}"


@dataclass(frozen=True)
class AddPicture:
    """Add the picture's name to a moved marks file; undone by writing its original bytes back."""

    root: Path
    path: Path
    picture: str
    original: bytes = field(repr=False)

    def apply(self) -> None:
        """Write the file again with the picture's name as its first field."""
        _write_bytes(self.path, with_picture(self.original.decode("utf-8"), self.picture).encode("utf-8"))

    def undo(self) -> None:
        """Write the original bytes back."""
        _write_bytes(self.path, self.original)

    def describe(self) -> str:
        """The step in a few words."""
        return f"adding the picture name to {_shown(self.root, self.path)}"


@dataclass(frozen=True)
class CopyMarks:
    """Copy the marks beside an outside picture into the human set, with the picture's name; undone by removing
    the copy. The original is only read."""

    root: Path
    source: Path
    target: Path
    picture: str

    def apply(self) -> None:
        """Write the copy, which must not exist yet."""
        text = with_picture(self.source.read_bytes().decode("utf-8"), self.picture)
        if self.target.exists():
            raise FileExistsError(errno.EEXIST, "A file of that name exists already", str(self.target))
        _write_bytes(self.target, text.encode("utf-8"))

    def undo(self) -> None:
        """Remove the copy."""
        self.target.unlink()

    def describe(self) -> str:
        """The step in a few words."""
        return f"copying {self.source} to {_shown(self.root, self.target)}"


@dataclass(frozen=True)
class WriteNew:
    """Write the format 2 project file; undone by removing it, as Inferra made it."""

    project: Project

    @property
    def path(self) -> Path:
        """Where the project file goes."""
        return Path(self.project.folder) / file_name(self.project.id)

    def apply(self) -> None:
        """Write the project file, leaving no temporary file behind when the write fails."""
        try:
            write_project(self.project)
        except BaseException:
            self.path.with_name(self.path.name + PART).unlink(missing_ok=True)
            raise

    def undo(self) -> None:
        """Remove the project file."""
        self.path.unlink()

    def describe(self) -> str:
        """The step in a few words."""
        return f"writing {self.path.name}"


def _steps(plan: MovePlan) -> list:
    """The steps of a planned move, in order. Raises OSError when a marks file cannot be read."""
    root = plan.folder
    steps: list = [MakeFolder(root, path) for path in plan.folders]
    steps += [MoveFile(root, m.source, m.target) for m in plan.moves]
    for m in plan.marks:
        steps += [MoveFile(root, m.source, m.target), AddPicture(root, m.target, m.picture, m.source.read_bytes())]
    steps += [CopyMarks(root, m.source, m.target, m.picture) for m in plan.copies]
    steps += [WriteNew(plan.project), MoveFile(root, root / PROJECT_FILE, root / (PROJECT_FILE + V1_SUFFIX))]
    return steps


def _journal(plan: MovePlan, steps: list) -> dict:
    """What the journal records: every rename, the marks files that gain a picture name, the copies, the
    folders made and the project file, all relative to the project folder."""
    root = plan.folder

    def rel(path: Path) -> str:
        return Path(path).relative_to(root).as_posix()

    return {"moves": [[rel(s.source), rel(s.target)] for s in steps if isinstance(s, MoveFile)],
            "marks": [[rel(s.path), s.picture] for s in steps if isinstance(s, AddPicture)],
            "copies": [rel(s.target) for s in steps if isinstance(s, CopyMarks)],
            "made": [rel(s.path) for s in steps if isinstance(s, MakeFolder)],
            "project_file": file_name(plan.project.id)}


def _write_journal(folder: Path, record: dict) -> None:
    """Write the journal whole, through a temporary file that never stays behind."""
    target = Path(folder) / JOURNAL
    temporary = target.with_name(JOURNAL + PART)
    try:
        temporary.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def move_project(folder: Path, code: str) -> Project:
    """Move a format 1 project to format 2, once, and return the format 2 project.

    Raises MoveRefused, before anything changes, when the folder cannot or need not be moved, and MoveFailed
    when a step fails: every step done is then put back, and left_behind names any that could not be.
    """
    folder = Path(folder)
    plan = plan_move(folder, code)
    try:
        steps = _steps(plan)
        _write_journal(folder, _journal(plan, steps))
    except OSError as error:
        log.error("could not start moving %s to the new layout: %s", folder, error)
        raise MoveFailed(f"Inferra could not start moving {folder.name} to the new layout: {_why(error)}. "
                         "Nothing in the folder has changed.") from error
    done: list = []
    step = None
    try:
        for step in steps:
            step.apply()
            done.append(step)
    except Exception as error:  # any failure puts back what was done; an interruption leaves the journal
        stuck = _undo(done)
        if not stuck:
            _forget_journal(folder)
        log.error("could not move %s to the new layout (%s): %s", folder, step.describe(), error)
        raise MoveFailed(_reason(folder, step.describe(), error, stuck), tuple(stuck)) from error
    _forget_journal(folder)
    log.info("moved %s to the new layout as project %s", folder, code)
    return plan.project


def _forget_journal(folder: Path) -> None:
    """Remove the journal of a move that finished or was put back whole. When the disk refuses, the journal
    stays, and the next start sees from the files that there is nothing left to do."""
    try:
        _drop_journal(folder)
    except OSError as error:
        log.warning("could not remove the journal of the move of %s: %s", folder, error)


def _undo(done: list) -> list[str]:
    """Undo the steps done, last first; returns each step that could not be undone, with its reason."""
    stuck = []
    for step in reversed(done):
        try:
            step.undo()
        except (OSError, ValueError) as undo_error:
            stuck.append(f"{step.describe()}: {_why(undo_error)}")
    return stuck


def _reason(folder: Path, step: str, error: BaseException, stuck: list[str]) -> str:
    """The plain sentences that say why a move failed and in what state it left the folder."""
    head = f"Inferra could not move {folder.name} to the new layout, because {step} failed: {_why(error)}."
    if not stuck:
        return head + " Every file is back where it was, and the project keeps its old project file."
    return (head + f" {len(stuck)} of the steps could not be undone, so some files are not back yet. "
            "Inferra puts them back at the next start.")
