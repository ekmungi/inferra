"""The numbers of a picture: for each named output, one value for the whole picture, such as an age or a count.

A marks file may hold them beside its objects, for a person's annotations and a model's answers alike:

    "numbers": {"age": {"value": 41.5, "low": 38.0, "high": 45.0}, "dots": 7}

"value" is the number. A model's answer may add "low" and "high", the ends of the range its own method gives for the
value. A plain number is read as its value.
"""

from __future__ import annotations

from collections.abc import Mapping

from inferra.json_files import real_number
from inferra.outputs import clean_named


def clean_number(raw: object) -> dict | None:
    """One number as {"value"} with "low" and "high" when they can be read; None when it has no finite value. Ends
    that run backwards are left out, because they name no range."""
    given = raw if isinstance(raw, Mapping) else {"value": raw}
    value, low, high = (real_number(given.get(key)) for key in ("value", "low", "high"))
    if value is None:
        return None
    if low is not None and high is not None and low > high:
        low = high = None
    return {"value": value, **({"low": low} if low is not None else {}), **({"high": high} if high is not None else {})}


def clean_numbers(raw: object) -> tuple[dict[str, dict], int]:
    """The numbers read from a file or a model, by output name, and how many entries could not be read
    (inferra.outputs.clean_named)."""
    return clean_named(raw, clean_number)
