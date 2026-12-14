"""How a model's number for a picture compares with the reference number, across many pictures.

Nothing here reads a file: the callers give each picture's reference and answered value. A difference is the model's
value minus the reference. The numbers shown are the mean absolute error (how far off the model is), the mean
difference (whether it is too high or too low as a rule) and the limits that hold about 95% of the differences, the
mean difference plus and minus 1.96 standard deviations, as an agreement plot of two measurements draws them.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence

from inferra.label_scores import Z_95

# A difference smaller than this share of its values is what is left of rounding in the computer, not a difference
NOISE = 1e-12


def difference(reference: float | None, answer: float | None) -> float | None:
    """The answer minus the reference; None without one of them, or when the result is no finite number, and
    0 for what only rounding left."""
    if reference is None or answer is None:
        return None
    off = answer - reference
    if abs(off) <= NOISE * max(abs(reference), abs(answer)):
        return 0.0
    return off if math.isfinite(off) else None


def _rank(row: Mapping) -> tuple:
    """The largest errors first, then the pictures that were not compared; by name where they are equal."""
    off = row["difference"]
    return off is None, -abs(off) if off is not None else 0.0, row["name"]


def _finite(value: float) -> float | None:
    """The value, or None when adding up huge differences left no finite number."""
    return value if math.isfinite(value) else None


def table(pictures: Sequence[Mapping]) -> dict:
    """One number across many pictures.

    pictures holds one {"media", "name", "reference", "answer"} each, where reference and answer are a number or
    None. Returns how many pictures there are, how many have a reference, an answer and both ("compared"); among the
    compared ones "mean_error" (the mean absolute difference), "bias" (the mean difference), "limits" (the two
    values that hold about 95% of the differences, None for fewer than two pictures) and "largest" (the largest
    absolute difference); and "rows", every picture with its "difference", the largest error first.
    """
    rows = [{**p, "difference": difference(p["reference"], p["answer"])} for p in pictures]
    off = [row["difference"] for row in rows if row["difference"] is not None]
    bias = _finite(math.fsum(d / len(off) for d in off)) if off else None
    if bias is not None and abs(bias) <= NOISE * len(off) * max(abs(row["reference"]) for row in rows if row["difference"] is not None):
        bias = 0.0
    spread = None
    if len(off) > 1 and bias is not None:
        try:
            spread = _finite(statistics.stdev(off))
        except OverflowError:
            spread = None
    limits = [_finite(bias - Z_95 * spread), _finite(bias + Z_95 * spread)] if spread is not None else [None]
    return {"pictures": len(rows), "with_reference": sum(p["reference"] is not None for p in pictures),
            "with_answer": sum(p["answer"] is not None for p in pictures), "compared": len(off),
            "mean_error": _finite(math.fsum(abs(d) / len(off) for d in off)) if off else None, "bias": bias,
            "limits": None if None in limits else limits,
            "largest": max(map(abs, off)) if off else None, "rows": sorted(rows, key=_rank)}
