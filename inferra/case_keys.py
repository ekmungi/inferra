"""Matching a case file's model keys to the ids Inferra gives model folders, through a project's hand-over record.

A case file's `seen` and `used_as` keys are the exporter's model ids. Inferra names a model after its folder, and
gives a folder whose name another model folder holds already a short suffix, so the exported "unet" may be listed
as "unet-1a2b". For a project the project command made, its hand-over record names each model's folder, so the
key can follow the folder to the id Inferra gave it. The key of a recorded model whose folder Inferra does not
list is dropped, so a model of the same name from elsewhere never shows the exported model's set. Other projects
match keys to Inferra's ids as they are.
"""

from __future__ import annotations

from pathlib import Path

from inferra.plugins import ModelSpec
from inferra.project_file import Project
from inferra.project_list import folder_key

KEY_MAX = 80  # characters of a case file's key that Inferra reads, as it cuts them


def key_map(project: Project, specs: list[ModelSpec]) -> dict[str, str | None]:
    """{case file key: Inferra's model id} for each recorded model, None for one whose folder Inferra does not list;
    {} without a record."""
    if project.handover is None:
        return {}
    by_folder = {folder_key(spec.folder): spec.id for spec in specs}
    keys = {}
    for model, folder in project.handover.models:
        keys[model[:KEY_MAX].lower()] = by_folder.get(folder_key(Path(folder)))
    return keys


def translated(case: dict, keys: dict[str, str | None]) -> dict:
    """A new case whose seen and used_as keys are renamed through keys; a key keys maps to None is dropped, and a
    key keys does not name stays."""
    return {**case, **{field: {keys.get(key, key): wording for key, wording in case.get(field, {}).items()
                               if keys.get(key, key) is not None}
                       for field in ("seen", "used_as")}}
