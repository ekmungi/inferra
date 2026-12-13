"""The hand-over record: what the project command wrote into a project, kept in project file format 3 or 4.

A project made from a hand-over folder carries one record:

    {"folder": "G:/exports/plates/inferra", "export_id": "plaque-study-plates-k3x9q2", "revision": "<64 hex>",
     "images": ["G:/exports/plates/inferra/images/plate-01.png"], "annotations": "G:/.../ground-truth/",
     "models": [{"id": "plaque-finder", "folder": "G:/exports/plates/models/plaque-finder"}],
     "unchecked": [], "left_out": []}

images and annotations are the entries the command wrote, so an update replaces exactly those; models maps each
manifest id to its folder; unchecked names the models the exporter did not check, and left_out the models that
could not be read at the last run. The command finds a project again by its export_id. A record of an export
with stored answers also holds "answers", the answers sets the command wrote, as [{"id": <model id>, "path": <the
set's path>}], so an update replaces exactly those; a record without stored answers has no such key.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from inferra.projects import ENTRIES_MAX

EXPORT_ID = re.compile(r"[a-z0-9-]{1,80}")  # the export's permanent name, as the export contract defines it
MODEL_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}")  # a manifest model id: lowercase, at most 80 characters
_REVISION = re.compile(r"[0-9a-f]{64}")
_RESERVED_ID = "marks"  # Inferra renames a model folder of this name, so no manifest id may be it


def is_model_id(text: object) -> bool:
    """Whether text is a model id the export contract allows: lowercase, at most 80 characters, never marks."""
    return isinstance(text, str) and MODEL_ID.fullmatch(text) is not None and text != _RESERVED_ID


@dataclass(frozen=True)
class Handover:
    """The record of a hand-over folder in the project made from it."""

    folder: str  # the hand-over folder's full path
    export_id: str
    revision: str
    images: tuple[str, ...] = ()  # the picture entries the command wrote
    annotations: str = ""  # the path of the reference set the command wrote
    models: tuple[tuple[str, str], ...] = ()  # (manifest id, full path of its folder), one per manifest model
    unchecked: tuple[str, ...] = ()  # the ids of the models whose packaged is false
    left_out: tuple[str, ...] = ()  # the ids of the models left out at the last run
    answers: tuple[tuple[str, str], ...] = ()  # (manifest id, path of its answers set), one per model with answers

    def to_json(self) -> dict:
        """The record as the project file stores it; "answers" only when the export has stored answers, so a
        record without them is written as it always was."""
        out = {"folder": self.folder, "export_id": self.export_id, "revision": self.revision,
               "images": list(self.images), "annotations": self.annotations,
               "models": [{"id": model_id, "folder": folder} for model_id, folder in self.models],
               "unchecked": list(self.unchecked), "left_out": list(self.left_out)}
        stored = [{"id": model_id, "path": path} for model_id, path in self.answers]
        return {**out, "answers": stored} if stored else out


def _strings(raw: object, name: str) -> tuple[str, ...]:
    """A list of strings, at most ENTRIES_MAX. Raises ValueError naming the field otherwise."""
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise ValueError(f"its {name} is not a list of texts")
    if len(raw) > ENTRIES_MAX:
        raise ValueError(f"its {name} holds more than {ENTRIES_MAX} entries")
    return tuple(raw)


def _ids(raw: object, name: str) -> tuple[str, ...]:
    """A list of valid model ids. Raises ValueError naming the field otherwise."""
    ids = _strings(raw, name)
    bad = next((item for item in ids if not is_model_id(item)), None)
    if bad is not None:
        raise ValueError(f"its {name} holds {bad!r}, which is not a model id")
    return ids


def _models(raw: object) -> tuple[tuple[str, str], ...]:
    """The record's models as (id, folder) pairs. Raises ValueError naming the first bad entry."""
    if not isinstance(raw, list) or len(raw) > ENTRIES_MAX:
        raise ValueError(f"its models are not a list of at most {ENTRIES_MAX} entries")
    pairs = []
    for entry in raw:
        if not isinstance(entry, dict) or not isinstance(entry.get("folder"), str) or not entry["folder"]:
            raise ValueError("a model in it has no folder")
        if not is_model_id(entry.get("id")):
            raise ValueError(f"its model id {entry.get('id')!r} is not a model id")
        pairs.append((entry["id"], entry["folder"]))
    return tuple(pairs)


def _answers(raw: object) -> tuple[tuple[str, str], ...]:
    """The record's answers sets as (model id, path) pairs. Raises ValueError naming the first bad entry."""
    if not isinstance(raw, list) or len(raw) > ENTRIES_MAX:
        raise ValueError(f"its answers are not a list of at most {ENTRIES_MAX} entries")
    pairs = []
    for entry in raw:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or not entry["path"]:
            raise ValueError("an answers set in it has no path")
        if not is_model_id(entry.get("id")):
            raise ValueError(f"its answers name {entry.get('id')!r}, which is not a model id")
        pairs.append((entry["id"], entry["path"]))
    return tuple(pairs)


def read_record(raw: object) -> Handover:
    """The record a project file holds. Raises ValueError with a plain reason when it is not one."""
    if not isinstance(raw, dict):
        raise ValueError("it is not a JSON object")
    folder = raw.get("folder")
    if not isinstance(folder, str) or not folder or not Path(folder).is_absolute():
        raise ValueError("its folder is not a full path")
    if not isinstance(raw.get("export_id"), str) or not EXPORT_ID.fullmatch(raw["export_id"]):
        raise ValueError("its export_id is not lowercase letters, digits and hyphens of at most 80 characters")
    if not isinstance(raw.get("revision"), str) or not _REVISION.fullmatch(raw["revision"]):
        raise ValueError("its revision is not 64 lowercase hexadecimal characters")
    if not isinstance(raw.get("annotations", ""), str):
        raise ValueError("its annotations entry is not a text")
    return Handover(folder, raw["export_id"], raw["revision"], images=_strings(raw.get("images", []), "images"),
                    annotations=raw.get("annotations", ""), models=_models(raw.get("models", [])),
                    unchecked=_ids(raw.get("unchecked", []), "unchecked"),
                    left_out=_ids(raw.get("left_out", []), "left_out"), answers=_answers(raw.get("answers", [])))
