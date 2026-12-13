"""The labels of a picture: for each named output, one class for the whole picture.

A marks file may hold them beside its objects, for a person's annotations and a model's answers alike:

    "labels": {"digit": {"cls": "7", "score": 0.97, "scores": {"7": 0.97, "1": 0.02}}, "parity": "odd"}

"cls" is the class. A model's answer may add "score", its confidence from 0 to 1, and "scores", the confidence of
each class it reports. A value that is plain text is read as its class.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from inferra.outputs import NAME_MAX, OUTPUTS_MAX

SCORES_MAX = 64  # class confidences kept for one label, the highest first


def _confidence(value: object) -> float | None:
    """A confidence from 0 to 1, or None; text, true and false are not confidences."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) and 0.0 <= number <= 1.0 else None


def _scores(raw: object) -> dict[str, float]:
    """The class confidences that can be read, the SCORES_MAX highest, in falling order."""
    if not isinstance(raw, Mapping):
        return {}
    read = ((str(name)[:NAME_MAX], _confidence(value)) for name, value in raw.items() if isinstance(name, str) and name)
    kept = sorted(((name, value) for name, value in read if value is not None), key=lambda pair: -pair[1])
    return dict(kept[:SCORES_MAX])


def clean_label(raw: object) -> dict | None:
    """One label as {"cls"} with "score" and "scores" when they can be read; None when it names no class."""
    if isinstance(raw, str):
        return {"cls": raw[:NAME_MAX]} if raw else None
    if not isinstance(raw, Mapping) or not isinstance(raw.get("cls"), str) or not raw["cls"]:
        return None
    score, scores = _confidence(raw.get("score")), _scores(raw.get("scores"))
    return {"cls": raw["cls"][:NAME_MAX], **({"score": score} if score is not None else {}),
            **({"scores": scores} if scores else {})}


def clean_labels(raw: object) -> tuple[dict[str, dict], int]:
    """The labels read from a file or a model, by output name, and how many entries could not be read.

    None gives no labels and no fault; anything else that is not an object counts as one unread entry. At most
    OUTPUTS_MAX labels are read, and each one beyond them counts as unread; a name is cut to NAME_MAX characters.
    A score that is no confidence is left out without counting, as an object's score is. The input is not changed.
    """
    if raw is None:
        return {}, 0
    if not isinstance(raw, Mapping):
        return {}, 1
    labels, unread = {}, max(0, len(raw) - OUTPUTS_MAX)
    for name, value in list(raw.items())[:OUTPUTS_MAX]:
        label = clean_label(value) if isinstance(name, str) and name else None
        if label is None:
            unread += 1
        else:
            labels[name[:NAME_MAX]] = label
    return labels, unread
