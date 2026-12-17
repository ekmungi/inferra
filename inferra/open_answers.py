"""The option `--answers <model id>` of `inferra open`: show the stored answers of one run beside the human annotations.

A project can hold the stored answers of many runs, and its page starts with the first of them. This module reads the
id the caller asks for, refuses a run the project does not hold, and refuses a running Inferra whose page would ignore
the run and show others. inferra.open_command calls it; docs/export-contract.md, section 8, describes the option.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from inferra.open_find import Stopped
from inferra.project_file import Project

SINCE = (0, 9)  # the first version whose page reads the run from the address
_NUMBERS = re.compile(r"(\d+)\.(\d+)")  # the start of a version, such as 0.9 in 0.9.0


def asked_id(text: str) -> str:
    """The model id the option names, in lowercase as Inferra keeps model ids; ValueError for an empty one."""
    found = text.strip().lower()
    if not found:
        raise ValueError("an empty model id")
    return found


def shows_answers(version: str, since: tuple[int, int] = SINCE) -> bool:
    """Whether the page of this version of Inferra reads the run, or with another since the model, from the address."""
    found = _NUMBERS.match(version)
    return found is not None and (int(found[1]), int(found[2])) >= since


def stop_for_old(version: str, asked: str | None, port: int) -> None:
    """Raise Stopped when a run is asked for and the running Inferra is too old to show it."""
    if asked is not None and not shows_answers(version):
        raise Stopped("old_inferra", f"The running Inferra, version {version}, cannot open on the answers of one run; "
                      f"version {SINCE[0]}.{SINCE[1]} can. Close its window, which stops any run in progress, and ask "
                      "again.", version=version, port=port)


def stop_for_old_model(version: str, asked: str | None, since: tuple[int, int], port: int) -> None:
    """Raise Stopped when one model is asked for and the running Inferra is too old to open with it."""
    if asked is not None and not shows_answers(version, since):
        raise Stopped("old_inferra", f"The running Inferra, version {version}, cannot open with one model chosen; "
                      f"version {since[0]}.{since[1]} can. Close its window, which stops any run in progress, and ask "
                      "again.", version=version, port=port)


def held_by(project: Project) -> list[str]:
    """The ids of the models whose stored answers a project holds."""
    return [entry.answers_of for entry in (*project.internal.annotations, *project.external.annotations) if entry.answers_of]


def stop_for_unknown(asked: str | None, held: Sequence[str], name: str) -> None:
    """Raise Stopped when a run is asked for whose stored answers the project does not hold."""
    if asked is None or asked in held:
        return
    raise Stopped("no_answers", f'The project "{name}" holds no stored answers of {asked}. '
                  + (f"It holds those of {len(held)} other run{'s' if len(held) > 1 else ''}." if held
                     else "It holds no run's stored answers at all."), answers=list(held))
