"""Moving Inferra 0.1's projects onto project files, once, without deleting anything.

Inferra 0.1 kept a project's pieces in four places: its folder in the data folder, the files added from
elsewhere in the data folder's .sources.json, the models' own model.json ("projects": [...]), and the
folder's layout.json. On its first start Inferra 0.2 writes a project.json into every project folder that has
none, gathering those pieces, and opens every project folder. The old files stay where they are, unread.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from inferra.plugins import ModelSpec
from inferra.projects import (LAYOUT_FILE, PROJECT_FILE, Project, check_project_name, clean_layout, folders_in,
                              project_name, read_open, write_open, write_project)
from inferra.sources import read_sources

log = logging.getLogger(__name__)

DEMO = "demo"  # the project of the demonstration files, which alone keeps the example models


def migrate(data_dir: Path, specs: list[ModelSpec]) -> list[str]:
    """Write a project.json into every project folder of the data folder that has none; returns their names.

    The first time, every project folder is also opened. A project that had only files added from elsewhere
    gets a folder of its own, so nothing it listed is lost.
    """
    data_dir = Path(data_dir)
    added = read_sources(data_dir)["media"]
    _make_missing_folders(data_dir, {entry["project"] for entry in added})
    written = []
    for folder in folders_in(data_dir):
        if not (folder / PROJECT_FILE).exists():
            write_project(_gathered(folder, added, specs))
            written.append(folder.name)
    if read_open(data_dir) is None:
        write_open(data_dir, folders_in(data_dir))
    return written


def _make_missing_folders(data_dir: Path, projects: set[str]) -> None:
    """A folder for each project named in .sources.json that has none; a name that cannot be a folder is skipped."""
    present = {folder.name.lower() for folder in folders_in(data_dir)}
    for project in projects:
        try:
            name = check_project_name(project)
        except ValueError:
            log.warning("files added to %r stay unlisted: the name cannot be a folder", project)
            continue
        if name.lower() not in present:
            (data_dir / name).mkdir(parents=True, exist_ok=True)
            present.add(name.lower())


def _gathered(folder: Path, added: list[dict], specs: list[ModelSpec]) -> Project:
    """A project.json for an Inferra 0.1 project folder, from the three places that described it."""
    key = folder.name.lower()
    files = [entry["path"] for entry in added if entry["project"].lower() == key]
    models = [spec.id for spec in specs if key in spec.projects]
    # A model that named no project was offered everywhere; the example models now stay in the demonstration
    models += [spec.id for spec in specs if not spec.projects and (not spec.example or key == DEMO)]
    return Project(folder, project_name(folder.name), files=tuple(dict.fromkeys(files)),
                   models=tuple(dict.fromkeys(models)), layout=clean_layout(_old_layout(folder)))


def _old_layout(folder: Path) -> dict:
    """The folder's layout.json, or {} when it is missing or unreadable."""
    path = folder / LAYOUT_FILE
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("cannot read %s, so the project starts without a layout", path)
        return {}
    return raw if isinstance(raw, dict) else {}
