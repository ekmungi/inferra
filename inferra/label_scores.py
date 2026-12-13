"""How a model's label for a picture compares with the reference label, for one picture and across many.

Nothing here reads a file: the callers give each picture's reference class and answered class. Accuracy, macro F1
over the classes that have a reference picture, and each class's recall are defined as a research project's own
scoring defines them, so the numbers agree when a project holds all of a run's validation pictures.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence

Z_95 = 1.959964  # the normal quantile of a two-sided 95% interval


def verdict(reference: Mapping | None, answer: Mapping | None) -> bool | None:
    """Whether a model's label is the reference's class; None when either side has no label."""
    if not reference or not answer:
        return None
    return reference["cls"] == answer["cls"]


def wilson(correct: int, total: int, z: float = Z_95) -> tuple[float, float] | None:
    """The Wilson score interval of correct out of total, at 95% unless z says otherwise; None without pictures."""
    if total <= 0:
        return None
    share, z2 = correct / total, z * z
    centre = share + z2 / (2 * total)
    spread = z * math.sqrt(share * (1 - share) / total + z2 / (4 * total * total))
    return max(0.0, (centre - spread) / (1 + z2 / total)), min(1.0, (centre + spread) / (1 + z2 / total))


def _ordered(declared: Sequence[str], occurring: set[str]) -> list[str]:
    """The classes that occur: the declared ones in their order, then any others in name order."""
    return [name for name in declared if name in occurring] + sorted(occurring - set(declared))


def _class_row(name: str, reference: int, answered: int, correct: int) -> dict:
    """One class's numbers; a rate without anything to divide by is None."""
    return {"name": name, "reference": reference, "answered": answered, "correct": correct,
            "recall": correct / reference if reference else None,
            "precision": correct / answered if answered else None,
            "f1": 2 * correct / (reference + answered) if reference + answered else None}


def _rank(row: Mapping) -> tuple:
    """Wrong answers first with the most confident on top, then correct ones, then pictures without a verdict."""
    group = {False: 0, True: 1, None: 2}[row["correct"]]
    return group, -(row["score"] if row["score"] is not None else -1.0), row["name"]


def table(pictures: Sequence[Mapping], classes: Sequence[str]) -> dict:
    """One label across many pictures.

    pictures holds one {"media", "name", "reference", "answer", "score"} each, where reference and answer are a
    class or None; classes is the label's declared order. Returns how many pictures there are, how many have a
    reference, an answer and both ("compared"); among the compared ones "correct", "accuracy", its Wilson
    "interval", "macro_f1" over the classes with a reference picture, "classes" (those that occur, declared ones
    first), "counts" (rows the reference class, columns the answered class) and "by_class"; and "rows", every
    picture with "correct" (None without a verdict), the most confident mistakes first.
    """
    compared = [p for p in pictures if p["reference"] is not None and p["answer"] is not None]
    pairs = Counter((p["reference"], p["answer"]) for p in compared)
    names = _ordered(classes, {name for pair in pairs for name in pair})
    correct = sum(count for (reference, answer), count in pairs.items() if reference == answer)
    by_class = [_class_row(name, sum(c for (r, _), c in pairs.items() if r == name),
                           sum(c for (_, a), c in pairs.items() if a == name), pairs.get((name, name), 0))
                for name in names]
    scored = [row["f1"] for row in by_class if row["reference"]]
    interval = wilson(correct, len(compared))
    rows = [{**p, "correct": None if p["reference"] is None or p["answer"] is None else p["reference"] == p["answer"]}
            for p in pictures]
    return {"pictures": len(pictures), "with_reference": sum(p["reference"] is not None for p in pictures),
            "with_answer": sum(p["answer"] is not None for p in pictures), "compared": len(compared),
            "correct": correct, "accuracy": correct / len(compared) if compared else None,
            "interval": list(interval) if interval else None,
            "macro_f1": sum(scored) / len(scored) if scored else None, "classes": names,
            "counts": [[pairs.get((r, a), 0) for a in names] for r in names], "by_class": by_class,
            "rows": sorted(rows, key=_rank)}
