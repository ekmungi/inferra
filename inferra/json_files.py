"""Reading JSON files that may be damaged or written by another tool, so that each damage is a ValueError.

Very deep nesting and enormous numbers are valid JSON, and Python answers them with errors of its own kind.
"""

from __future__ import annotations

import json
import math
from numbers import Real
from pathlib import Path


def parse_json(text: str, whole_text: bool = False) -> object:
    """JSON content from its text. Raises ValueError for text that is not JSON or is nested too deeply.

    whole_text puts a question mark for each half of a character pair, which an answer to the page cannot hold in a
    name. It is for content that is shown; a path keeps its half, because the file it names may have it too.
    """
    try:
        raw = json.loads(text)
        if whole_text:
            raw = json.loads(json.dumps(raw, ensure_ascii=False).encode("utf-8", "replace"))
        return raw
    except RecursionError:
        raise ValueError("it is nested too deeply") from None


def read_json(path: Path, whole_text: bool = False) -> object:
    """A JSON file's content, as parse_json gives it. Raises OSError when the disk refuses, and ValueError for a
    damaged file."""
    return parse_json(Path(path).read_text(encoding="utf-8"), whole_text)


def real_number(value: object) -> float | None:
    """A finite number as a float, a numpy number included; None for anything else. Text, true and false are no
    numbers."""
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def positive_number(raw: object) -> float | None:
    """raw as a float when it is a finite number above 0, otherwise None; true, false and text are not numbers."""
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    try:
        number = float(raw)
    except OverflowError:  # a whole number too large for a float
        return None
    return number if math.isfinite(number) and number > 0 else None
