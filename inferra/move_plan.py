"""Planning the move of a format 1 project to format 2, worked out from the disk without changing anything on it.

The move (carried out by inferra.move_v1) makes images/ and annotations/, moves every picture, slide and video
directly in the project folder into images/ with its sidecar files, and moves the project's marks files into
the set annotations/human/, each with the name of its picture added. Subfolders that hold pictures stay where
they are and are listed as internal images entries. Marks that sat beside a picture kept outside the project
folder are copied into the set, because Inferra never writes or moves anything there. The format 1 file's
files, models and layout carry over into the format 2 file. A marks file whose picture cannot be found stays
where it is and is named in the plan.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from inferra.annotation_sets import SETS_FOLDER, free_file_name
from inferra.media import kind_of
from inferra.project_file import Entries, Project, SetEntry, is_code, project_files
from inferra.project_list import IMAGES_FOLDER, LIST_FILE
from inferra.projects import LAYOUT_FILE, PROJECT_FILE
from inferra.projects import Project as ProjectV1
from inferra.projects import read_project as read_v1
from inferra.scoring import MARKS_SUFFIX, read_marks
from inferra.sources import SOURCES_FILE, MediaInfo, media_id, media_in

log = logging.getLogger(__name__)

HUMAN_SET = "annotations/human/"
HUMAN_LABEL = "Human annotations"
V1_SUFFIX = ".v1"  # project.json becomes project.json.v1 and is kept
JOURNAL = ".inferra-move.json"  # hidden; while it exists, a move of the folder is under way or was interrupted
MARKS_FOLDER = "marks"  # where format 1 kept the marks of pictures outside the project folder
CASE_SUFFIX = ".case.json"
KEPT_NAMES = {PROJECT_FILE, LAYOUT_FILE, LIST_FILE, SOURCES_FILE, JOURNAL}  # never taken along as a sidecar
NOT_ENTRIES = {IMAGES_FOLDER, SETS_FOLDER, MARKS_FOLDER}  # subfolders never listed as an images entry of their own
_ID_AT_END = re.compile(r"-([0-9a-f]{12})$")  # format 1 named an outside picture's marks "<stem>-<media id>"


class MoveRefused(ValueError):
    """The folder cannot be moved to format 2; nothing in it has changed."""


@dataclass(frozen=True)
class FileMove:
    """A file or folder that moves, by renaming, from source to target."""

    source: Path
    target: Path


@dataclass(frozen=True)
class MarksMove:
    """A marks file that goes from source to target in the human set, gaining the name of its picture."""

    source: Path
    target: Path
    picture: str


@dataclass(frozen=True)
class MovePlan:
    """Everything a move does: the folders it makes, the files it moves, the marks it moves or copies into the
    human set, the format 2 project it writes, and the marks files that stay (relative paths)."""

    folder: Path
    folders: tuple[Path, ...]
    moves: tuple[FileMove, ...]
    marks: tuple[MarksMove, ...]
    project: Project
    left: tuple[str, ...]
    copies: tuple[MarksMove, ...] = ()


def _readable_v1(folder: Path) -> ProjectV1:
    """The format 1 project in a folder. Raises MoveRefused when the folder cannot or need not be moved."""
    if (folder / JOURNAL).exists():
        raise MoveRefused(f"An earlier move of {folder.name} to the new layout is not finished. "
                          "Inferra puts it back when it starts again.")
    files = project_files(folder)
    if files:
        raise MoveRefused(f"{folder.name} holds a project file of the new layout already "
                          f"({', '.join(p.name for p in files)}), so it is not moved.")
    if (folder / (PROJECT_FILE + V1_SUFFIX)).exists():
        raise MoveRefused(f"{folder.name} holds {PROJECT_FILE}{V1_SUFFIX}, the file an earlier move kept, "
                          "so it is not moved again.")
    if not (folder / PROJECT_FILE).is_file():
        raise MoveRefused(f"{folder} holds no {PROJECT_FILE}, so there is nothing to move.")
    v1 = read_v1(folder)
    if v1.error:
        raise MoveRefused(f"{v1.error} The project stays as it is.")
    return v1


def outside_media(v1: ProjectV1) -> list[MediaInfo]:
    """The pictures, slides and videos a format 1 project lists from elsewhere, named as format 1 names them,
    each once. Entries that are missing are skipped."""
    found, seen = [], set()
    for entry in v1.files:
        path = Path(entry)
        try:
            if path.is_file():
                items = [MediaInfo(media_id(path), path.name, path, v1.id, kind_of(path))] if kind_of(path) else []
            elif path.is_dir():
                items = media_in(path, v1.id, prefix=f"{path.name}/")
            else:
                items = []
        except OSError as error:
            log.warning("cannot list %s of project %s: %s", entry, v1.name, error)
            items = []
        for item in items:
            if item.id not in seen:
                seen.add(item.id)
                found.append(item)
    return found


def _movable(path: Path) -> dict | None:
    """A marks file's marks when the move can take it: readable, and naming no picture of its own yet."""
    try:
        raw = json.loads(Path(path).read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict) or "picture" in raw:
        return None
    return read_marks(path)


def _sidecars(picture: Path, listing: dict[str, Path]) -> list[Path]:
    """The files beside a picture that belong to it: its case file and its resolution files."""
    found = []
    for name in (picture.stem + CASE_SUFFIX, picture.name + ".json", picture.stem + ".json"):
        path = listing.get(os.path.normcase(name))
        if (path is not None and path.is_file() and path.name not in KEPT_NAMES and not path.name.endswith(MARKS_SUFFIX)
                and not _like_project_file(path.name)):
            found.append(path)
    return found


def _like_project_file(name: str) -> bool:
    """Whether a file name looks like a format 2 project file, which is never a sidecar."""
    return name.startswith("project_inferra_") and name.endswith(".json")


def _top_moves(folder: Path, top: list[Path], listing: dict[str, Path]) -> tuple[list[FileMove], set[str]]:
    """The moves of the pictures directly in the folder, with their sidecars and slide data folders, and the
    names of the folders that move along."""
    moves, taken, moved_dirs = [], set(), set()
    images = folder / IMAGES_FOLDER
    for picture in top:
        along = _sidecars(picture, listing)
        data = listing.get(os.path.normcase(picture.stem)) if picture.suffix.lower() == ".mrxs" else None
        if data is not None and data.is_dir():  # a MIRAX slide keeps its data in a folder of its own name
            along.append(data)
            moved_dirs.add(data.name)
        for source in (picture, *along):
            if os.path.normcase(source.name) not in taken:
                taken.add(os.path.normcase(source.name))
                moves.append(FileMove(source, images / source.name))
    return moves, moved_dirs


def _marks_beside(pictures: Iterable[tuple[Path, str]], claimed: set[str]) -> list[tuple[Path, str]]:
    """(marks file, picture name) for each picture that is not a video and has a marks file beside it; the first
    picture of a stem takes the file."""
    found = []
    for path, name in pictures:
        marks = path.with_name(path.stem + MARKS_SUFFIX)
        if kind_of(path) != "video" and os.path.normcase(str(marks)) not in claimed and marks.is_file():
            claimed.add(os.path.normcase(str(marks)))
            found.append((marks, name))
    return found


def _subfolders(folder: Path, moved_dirs: set[str]) -> tuple[list[str], list[MediaInfo]]:
    """The subfolders that become images entries, and the pictures in them and in an existing images/ folder."""
    entries, pictures = [], []
    for child in sorted(p for p in folder.iterdir() if p.is_dir()):
        name = os.path.normcase(child.name)
        if child.name.startswith(".") or child.name in moved_dirs or name in NOT_ENTRIES - {IMAGES_FOLDER}:
            continue
        found = media_in(child, "", prefix=f"{child.name}/")
        if found and name != IMAGES_FOLDER:
            entries.append(f"{child.name}/")
        pictures += found
    return entries, pictures


def _outside_marks(folder: Path, outside: list[MediaInfo]) -> tuple[list[tuple[Path, str]], list[str], set[str]]:
    """(marks file, picture name) for the files of the marks/ folder whose picture is found by its media id, the
    files that stay, and the ids of the pictures found."""
    by_id = {item.id: item for item in outside}
    found, left, ids = [], [], set()
    marks_dir = folder / MARKS_FOLDER
    paths = sorted(marks_dir.glob("*" + MARKS_SUFFIX)) if marks_dir.is_dir() else []
    for path in (p for p in paths if p.is_file()):
        match = _ID_AT_END.search(path.name[: -len(MARKS_SUFFIX)])
        item = by_id.get(match.group(1)) if match else None
        if item is None:
            left.append(f"{MARKS_FOLDER}/{path.name}")
            continue
        ids.add(item.id)
        found.append((path, item.name))
    return found, left, ids


def _into_set(folder: Path, moved: list[tuple[Path, str]], copied: list[tuple[Path, str]]):
    """The marks files that move and those that are copied into the human set, with free names there; the
    classes their marks use, in order; and the moved files the move cannot take, which stay (relative paths)."""
    human = folder / HUMAN_SET
    taken = [p.name for p in human.iterdir()] if human.is_dir() else []
    marks, copies, classes, unreadable = [], [], {}, []
    for group, sources in ((marks, moved), (copies, copied)):
        for source, picture in sources:
            read = _movable(source)
            if read is None:  # a copy whose original cannot be read is simply not made
                if group is marks:
                    unreadable.append(source.relative_to(folder).as_posix())
                continue
            target = human / free_file_name(PurePosixPath(picture).stem, taken)
            taken.append(target.name)
            group.append(MarksMove(source, target, picture))
            classes.update(dict.fromkeys(m["cls"] for m in read["marks"]))
    return marks, copies, tuple(classes), unreadable


def plan_move(folder: Path, code: str) -> MovePlan:
    """Plan the move of the format 1 project in folder to format 2 under code, changing nothing.

    Raises MoveRefused when the folder holds no readable project.json, was moved already, holds a project file
    of format 2 or an unfinished move, or when a file would land where one exists already.
    """
    folder = Path(folder)
    if not is_code(code):
        raise MoveRefused(f"{code!r} is not a project code.")
    v1 = _readable_v1(folder)
    listing = {os.path.normcase(p.name): p for p in folder.iterdir()}
    top = sorted(p for p in listing.values() if p.is_file() and not p.name.startswith(".") and kind_of(p))
    moves, moved_dirs = _top_moves(folder, top, listing)
    entries, inside = _subfolders(folder, moved_dirs)
    outside = outside_media(v1)
    from_marks_folder, unmatched, matched = _outside_marks(folder, outside)
    claimed: set[str] = set()
    beside = _marks_beside(((p, f"{IMAGES_FOLDER}/{p.name}") for p in top), claimed)
    beside += _marks_beside(((m.path, m.name) for m in inside), claimed)
    copied = _marks_beside(((m.path, m.name) for m in outside if m.id not in matched), set())
    marks, copies, classes, unreadable = _into_set(folder, beside + from_marks_folder, copied)
    orphans = [p.name for p in sorted(folder.glob("*" + MARKS_SUFFIX))
               if p.is_file() and os.path.normcase(str(p)) not in claimed]
    sets = (SetEntry(HUMAN_SET, HUMAN_LABEL, "marks", "points", classes),) if marks or copies else ()
    project = Project(folder, code, v1.name, note=v1.note, mpp=v1.mpp,
                      internal=Entries(images=(f"{IMAGES_FOLDER}/", *entries), annotations=sets),
                      external=Entries(images=v1.files), models=v1.models, layout=dict(v1.layout))
    folders = _folders(folder, bool(sets))
    _refuse_taken(folder, [m.target for m in moves] + [m.target for m in (*marks, *copies)])
    return MovePlan(folder, folders, tuple(moves), tuple(marks), project, (*orphans, *unmatched, *unreadable),
                    tuple(copies))


def _folders(folder: Path, with_set: bool) -> tuple[Path, ...]:
    """The folders the move makes, parents first. Raises MoveRefused when a file stands where one belongs."""
    wanted = [folder / IMAGES_FOLDER, folder / SETS_FOLDER] + ([folder / HUMAN_SET] if with_set else [])
    for path in wanted:
        if path.exists() and not path.is_dir():
            raise MoveRefused(f"{path.relative_to(folder).as_posix()} is a file, but the new layout needs a folder "
                              "of that name. Rename the file first.")
    return tuple(p for p in wanted if not p.exists())


def _refuse_taken(folder: Path, targets: list[Path]) -> None:
    """Raise MoveRefused when any target exists already, naming the first few."""
    taken = [t.relative_to(folder).as_posix() for t in targets if t.exists()]
    if taken:
        raise MoveRefused(f"The move would put files where files exist already ({', '.join(taken[:3])}), "
                          "so the project stays as it is.")
