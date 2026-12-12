"""What Inferra's commands other than the server share: a parser for which wrong arguments are exit code 1, and the
one line of JSON a command answers with.

The commands keep the export contract's exit codes: 0 for success, 2 for a refusal the caller can act on, and 1
for any other failure, wrong arguments included. argparse's own code for wrong arguments is 2, so it is replaced.
"""

from __future__ import annotations

import argparse
import json
import sys

SUCCESS, FAILURE, REFUSED = 0, 1, 2


class WrongArguments(Exception):
    """The command line does not say what the command needs."""


class Arguments(argparse.ArgumentParser):
    """A parser for which wrong arguments are a failure, code 1, where argparse's own code 2 means a refusal here."""

    def error(self, message: str) -> None:  # type: ignore[override]
        """Print the usage on the error stream and stop parsing with the reason."""
        self.print_usage(sys.stderr)
        raise WrongArguments(message)


def print_json(answer: dict) -> None:
    """Print the answer as one line of UTF-8 JSON, whatever the console's own encoding."""
    text = json.dumps(answer, ensure_ascii=False) + "\n"
    sys.stdout.flush()
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is None:
        sys.stdout.write(text)
        return
    buffer.write(text.encode("utf-8"))
    buffer.flush()
