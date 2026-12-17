"""The option `--model <model id>` of `inferra open`: open a project with one model chosen, ready for a new picture.

This module finds the model the caller names among the models the running Inferra lists for the project, and refuses
one that the project does not offer, whose folder is missing, or that cannot run, each with a reason a person can read.
inferra.open_command calls it; docs/export-contract.md, section 8, describes the option.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import PurePath

from inferra.open_find import Stopped

SINCE = (0, 13)  # the first version whose page reads the model from the address
SUFFIX = r"-[0-9a-f]{4}"  # what Inferra adds to a model's id when another folder has the same name (inferra.plugins)


def _offered_id(asked: str, offered: Sequence[str]) -> str | None:
    """The offered id the asked name means: itself, or the one Inferra gave a folder of that name with a suffix."""
    if asked in offered:
        return asked
    return next((found for found in offered if re.fullmatch(re.escape(asked) + SUFFIX, found)), None)


def _missing_folder(asked: str, project: Mapping) -> str:
    """Where Inferra looked for the model's folder, as the project's problems say it; "" when they do not."""
    for problem in project.get("problems") or []:
        path = str(problem.get("path", "")) if problem.get("kind") == "model" else ""
        if path and PurePath(path).name.lower() == asked:
            return path
    return ""


def model_to_open(asked: str, project: Mapping, models: Sequence[Mapping]) -> str:
    """The id to open the project on. project is its entry of /api/projects and models the answer of /api/models.
    Raises Stopped when the project does not offer the model, its folder is missing, or it cannot run."""
    name, offered = project.get("name", ""), [str(model) for model in project.get("models") or []]
    found = _offered_id(asked, offered)
    if found is None:
        raise Stopped("no_model", f'The project "{name}" does not offer the model {asked}. '
                      + (f"It offers {', '.join(offered)}." if offered else "It offers no model that can run."),
                      models=offered)
    spec = next((model for model in models if model.get("id") == found), None)
    if spec is None:
        where = _missing_folder(asked, project)
        raise Stopped("model_not_ready", f'The project "{name}" names the model {asked}, but its folder is missing'
                      + (f": {where}" if where else "."), model=found)
    if not spec.get("available"):
        raise Stopped("model_not_ready", f"The model {asked} cannot run: {spec.get('error') or 'Inferra cannot read it.'}",
                      model=found)
    return found
