"""`inferra project <hand-over folder> [--data <folder>]`: make or update the Inferra project of a hand-over folder.

It answers with one JSON object on standard output and exits with code 0 when it succeeds, 2 when it refuses the
hand-over folder, and 1 for any other failure, wrong arguments included. It loads none of the server's code, so
it runs whether Inferra is running or not. docs/export-contract.md, section 4, describes it for exporters.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path

from inferra.__main__ import HOME
from inferra.handover_project import Appeared, Outcome, create, find_project, is_unchanged, unchanged, update
from inferra.handover_read import Handed, Model, Refusal, read_handed, readable_models
from inferra.project_file import Project

log = logging.getLogger(__name__)

SUCCESS, FAILURE, REFUSED = 0, 1, 2  # the exit codes the export contract gives


class _WrongArguments(Exception):
    """The command line does not say what the command needs."""


class _Arguments(argparse.ArgumentParser):
    """A parser for which wrong arguments are a failure, code 1, where argparse's own code 2 means a refusal here."""

    def error(self, message: str) -> None:  # type: ignore[override]
        """Print the usage on the error stream and stop parsing with the reason."""
        self.print_usage(sys.stderr)
        raise _WrongArguments(message)


def _parser() -> _Arguments:
    """The command's arguments: the hand-over folder and Inferra's data folder."""
    parser = _Arguments(prog="inferra project", description="Make or update the Inferra project of a hand-over folder.")
    parser.add_argument("folder", type=Path, help="the hand-over folder an exporter wrote")
    parser.add_argument("--data", type=Path, default=HOME / "data",
                        help="Inferra's folder of projects, as when Inferra starts (default: ~/.inferra/data)")
    return parser


def _answer(outcome: Outcome, handed: Handed) -> dict:
    """The answer of a command that succeeded."""
    return {"ok": True, "outcome": outcome.outcome, "project": outcome.project.id, "name": outcome.project.name,
            "folder": str(outcome.project.folder), "revision": handed.revision, "pictures": len(handed.pictures),
            "models": list(outcome.models), "warnings": list(outcome.warnings)}


def _existing(project: Project, handed: Handed, models: tuple[Model, ...], left_out: dict[str, str]) -> Outcome:
    """The outcome for an export that has its project: unchanged, or updated where it changed."""
    if is_unchanged(project, handed):
        return unchanged(project, handed, models, left_out)
    return update(project, handed, models, left_out)


def run(argv: list[str], clock: Callable[[], date] = date.today) -> tuple[int, dict]:
    """Run the command on its arguments and return the exit code and the answer; clock dates a new project's code."""
    try:
        args = _parser().parse_args(argv)
    except _WrongArguments as error:
        return FAILURE, {"ok": False, "reason": str(error)}
    except SystemExit as stop:  # --help printed the help and asked to stop
        return (stop.code if isinstance(stop.code, int) else FAILURE), {}
    try:
        handed = read_handed(args.folder)
        models, left_out = readable_models(handed)
        data_dir = Path(args.data).resolve()
        project = find_project(data_dir, handed.export_id)
        if project is None:
            try:
                outcome = create(data_dir, handed, models, left_out, clock())
            except Appeared as appeared:  # another run made the project meanwhile: bring that one up to date
                outcome = _existing(appeared.project, handed, models, left_out)
        else:
            outcome = _existing(project, handed, models, left_out)
    except Refusal as refusal:
        return REFUSED, {"ok": False, "reason": str(refusal)}
    except Exception as error:  # any other failure still answers in JSON, and the traceback goes to the error stream
        log.exception("the project command failed")
        return FAILURE, {"ok": False, "reason": str(error) or type(error).__name__}
    return SUCCESS, _answer(outcome, handed)


def _print(answer: dict) -> None:
    """Print the answer as one line of UTF-8 JSON, whatever the console's own encoding."""
    text = json.dumps(answer, ensure_ascii=False) + "\n"
    sys.stdout.flush()
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is None:
        sys.stdout.write(text)
        return
    buffer.write(text.encode("utf-8"))
    buffer.flush()


def main(argv: list[str]) -> int:
    """Run the command, print its answer, and return the exit code."""
    code, answer = run(argv)
    if answer:
        _print(answer)
    return code
