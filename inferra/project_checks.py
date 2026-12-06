"""The problems the status bar lists for a project: the items that are missing, and files Inferra found but
cannot show.

A missing images entry, set folder, other file or model is named with the full path where Inferra looked.
Other problems carry a plain message: a project file that cannot be read, annotation files that name no
picture or a picture another file of the set has already, annotation files whose picture is not in the
project (kept, and shown again when the picture is back), marks files that belong to no set, and two files
with one name. Annotations of pictures under a missing images entry are not reported again.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable, Sequence
from pathlib import Path

from inferra.annotation_sets import SetIndex, shown_sets
from inferra.plugins import MODEL_FILE
from inferra.project_file import Problem, Project
from inferra.project_media import entry_problems, missing_prefixes, resolved
from inferra.projects import MARKS_FOLDER, is_path
from inferra.scoring import MARKS_SUFFIX
from inferra.sources import MediaInfo

NAMES_SHOWN = 3  # names a problem spells out before it says "and N more"


def _nfc(text: str) -> str:
    """Text in the one Unicode form names are compared in."""
    return unicodedata.normalize("NFC", text)


def _some(names: Sequence[str]) -> str:
    """"a, b, c and 4 more"."""
    more = len(names) - NAMES_SHOWN
    shown = ", ".join(names[:NAMES_SHOWN])
    return f"{shown} and {more} more" if more > 0 else shown


def _under(name: str, prefixes: Iterable[str]) -> bool:
    """Whether a picture name falls under one of the name prefixes of missing images entries: a folder's prefix
    ends with a slash (or is "" for the whole project folder), and a file's prefix is its whole name."""
    return any(name.startswith(p) if p == "" or p.endswith("/") else name == p for p in prefixes)


def annotation_problems(project: Project, sets: Sequence[SetIndex], names: set[str]) -> list[Problem]:
    """One problem for each set whose files name pictures that are not in the project. The files are kept,
    and their annotations show again when the pictures are back. Pictures under a missing images entry are
    left out, because that entry is reported already."""
    present = {_nfc(name) for name in names}
    prefixes = tuple(_nfc(p) for p in missing_prefixes(project))
    problems = []
    for index in sets:
        gone = sorted(p for p in index.files if p not in present and not _under(p, prefixes))
        if len(gone) == 1:
            message = (f"An annotation file in this set is for a picture that is not in the project: {gone[0]}. "
                       "The file is kept, and its annotations show again when the picture is back.")
        elif gone:
            message = (f"{len(gone)} annotation files in this set are for pictures that are not in the project: "
                       f"{_some(gone)}. The files are kept, and their annotations show again when the pictures "
                       "are back.")
        else:
            continue
        problems.append(Problem(index.section, "annotations", str(index.folder), message))
    return problems


def _set_folders(project: Project) -> set[str]:
    """The folders of the sets the project shows, as the system compares folder names."""
    folders = set()
    for section, entry in shown_sets(project):
        try:
            folders.add(str(resolved(project, section, entry.path).resolve()).casefold())
        except OSError:
            continue  # a folder on a drive that cannot be reached holds none of these files
    return folders


def leftover_marks(project: Project) -> list[Problem]:
    """One problem for the marks files directly in the project folder and one for those in its marks/ folder,
    such as those the move to the new layout could not match to a picture. They belong to no set, so they are
    not shown. A folder that is itself a set's folder is left out."""
    folder = Path(project.folder)
    in_sets = _set_folders(project)
    problems = []
    for where in (folder, folder / MARKS_FOLDER):
        if not where.is_dir() or str(where.resolve()).casefold() in in_sets:
            continue
        names = sorted(p.name for p in where.glob("*" + MARKS_SUFFIX) if p.is_file())
        if len(names) == 1:
            message = f"An annotation file in this folder belongs to no annotation set, so it is not shown: {names[0]}."
        elif names:
            message = (f"{len(names)} annotation files in this folder belong to no annotation set, so they are not "
                       f"shown: {_some(names)}.")
        else:
            continue
        problems.append(Problem("internal", "annotations", str(where), message))
    return problems


def duplicate_names(media: Sequence[MediaInfo]) -> list[Problem]:
    """One problem for each name that two or more files of the project share, naming every file. Annotations
    are found by the name, so such files show the same annotations."""
    by_name: dict[str, list[MediaInfo]] = {}
    for item in media:
        by_name.setdefault(_nfc(item.name), []).append(item)
    problems = []
    for name, items in by_name.items():
        if len(items) > 1:
            paths = [str(item.path) for item in items]
            problems.append(Problem("project", "problem", paths[1], (
                f"{len(items)} files have the name {name} in this project: {_some(paths)}. Annotations are found by "
                "the name, so these files show the same annotations. Rename one of the folders to tell them apart.")))
    return problems


def file_problems(project: Project, media: Sequence[MediaInfo], sets: Sequence[SetIndex]) -> list[Problem]:
    """Every problem with a project's files, in the order the status bar lists them: a project file that cannot
    be read (then nothing else), missing entries, problems of set files, annotation files whose picture is gone,
    marks files outside any set, and names shared by two files."""
    if project.error:
        return [Problem("project", "problem", str(project.folder), project.error)]
    problems = entry_problems(project)
    problems += [problem for index in sets for problem in index.problems]
    problems += annotation_problems(project, sets, {item.name for item in media})
    problems += leftover_marks(project)
    problems += duplicate_names(media)
    return problems


def model_problems(project: Project, known_ids: set[str], models_dir: Path | None) -> list[Problem]:
    """Every model the project names that Inferra cannot find: a model id it does not know, named where the
    shared models folder would hold it, and a model folder elsewhere that holds no model.json."""
    problems = []
    for entry in project.models:
        if is_path(entry):
            if not (Path(entry) / MODEL_FILE).is_file():
                problems.append(Problem("models", "model", str(Path(entry))))
        elif entry not in known_ids:
            problems.append(Problem("models", "model", str(Path(models_dir) / entry) if models_dir else entry))
    return problems
