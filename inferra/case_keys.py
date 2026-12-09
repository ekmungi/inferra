"""Matching a case file's model keys to the ids Inferra gives model folders, through a project's hand-over record.

A case file's `seen` and `used_as` keys are the exporter's model ids. Inferra names a model after its folder, and
gives a folder whose name another model folder holds already a short suffix, so the exported "unet" may be listed
as "unet-1a2b". For a project the project command made, its hand-over record names each model's folder, so the
key can follow the folder to the id Inferra gave it. Other projects match keys to Inferra's ids as they are.
"""

from __future__ import annotations

from pathlib import Path

from inferra.plugins import ModelSpec
from inferra.project_file import Project
from inferra.project_list import folder_key

KEY_MAX = 80  # characters of a case file's key that Inferra reads, as it cuts them


def key_map(project: Project, specs: list[ModelSpec]) -> dict[str, str]:
    """{case file key: Inferra's model id} for each recorded model whose folder Inferra lists; {} without a record."""
    if project.handover is None:
        return {}
    by_folder = {folder_key(spec.folder): spec.id for spec in specs}
    keys = {}
    for model, folder in project.handover.models:
        found = by_folder.get(folder_key(Path(folder)))
        if found is not None:
            keys[model[:KEY_MAX].lower()] = found
    return keys


def translated(case: dict, keys: dict[str, str]) -> dict:
    """A new case whose seen and used_as keys are renamed through keys; a key keys does not name stays."""
    return {**case, **{field: {keys.get(key, key): wording for key, wording in case.get(field, {}).items()}
                       for field in ("seen", "used_as")}}
