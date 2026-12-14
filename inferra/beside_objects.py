"""What a model gives beside its objects for the picture it was shown: labels, areas, numbers, heat maps and landmarks.

A model's detect returns the list of its objects, or an object {"objects": [...], "labels": {...}, "areas": {...},
"numbers": {...}, "heat": {...}, "landmarks": {...}}, every key optional. Only what the model's card declares
(inferra.outputs) is kept, and a run says how much of the rest it dropped, so that a wrong name in a card is seen rather than guessed at.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import NamedTuple

from inferra.area_results import run_areas
from inferra.heat_maps import run_heat
from inferra.labels import clean_labels
from inferra.landmarks import run_landmarks
from inferra.outputs import LABEL, NUMBER
from inferra.picture_numbers import clean_numbers
from inferra.plugins import ModelSpec


class Shown(NamedTuple):
    """What a model was shown: the box (x0, y0, x1, y1) read for it, the part of that box the run is of, both in
    picture pixels, whether that part is the whole picture, and the (width, height) of the image it was given."""

    box: tuple[int, int, int, int]
    region: tuple[int, int, int, int]
    whole: bool
    size: tuple[int, int]


def split(answer: object) -> tuple[list, Mapping]:
    """A model's objects, and what it gave beside them as it gave it ({} without any)."""
    if isinstance(answer, Mapping):
        return list(answer.get("objects") or []), answer
    return answer, {}


def _labels_warning(count: int) -> str:
    """What a run says when the model gave labels its card does not declare."""
    if count == 1:
        return "1 label from the model was dropped, because the model's card does not declare its output or its class."
    return (f"{count:,} labels from the model were dropped, because the model's card does not declare their output "
            "or their class.")


def _areas_warning(count: int) -> str:
    """What a run says when the model gave areas that could not be used."""
    return (f"{count:,} of the model's areas {'was' if count == 1 else 'were'} dropped, because the model's card "
            "declares no areas output of that name or the map is not a 2-D array of class numbers.")


def _numbers_warning(count: int) -> str:
    """What a run says when the model gave numbers that could not be used."""
    if count == 1:
        return "1 number from the model was dropped, because the model's card does not declare its output or it is no number."
    return (f"{count:,} numbers from the model were dropped, because the model's card does not declare their output "
            "or they are no numbers.")


def _heat_warning(count: int) -> str:
    """What a run says when the model gave heat maps that could not be used."""
    maps = "1 heat map from the model was" if count == 1 else f"{count:,} heat maps from the model were"
    return f"{maps} dropped, because the model's card declares no heat output of that name or it is no 2-D array of numbers."


def _landmarks_warning(count: int) -> str:
    """What a run says when the model gave landmarks that could not be used."""
    given = "1 landmark from the model was" if count == 1 else f"{count:,} landmarks from the model were"
    return (f"{given} dropped, because the model's card declares no landmarks output or point of that name or the place is "
            "no [x, y].")


def declared_labels(raw: object, spec: ModelSpec) -> tuple[dict, int]:
    """The labels a model gave that its card declares, and how many were dropped: one that cannot be read, one
    for an output the card does not declare as a label, and one whose class is not among the output's classes."""
    labels, dropped = clean_labels(raw)
    declared = {output.name: output.classes for output in spec.outputs if output.kind == LABEL}
    kept = {name: label for name, label in labels.items() if name in declared and label["cls"] in declared[name]}
    return kept, dropped + len(labels) - len(kept)


def declared_of(raw: object, spec: ModelSpec, kind: str, clean: Callable[[object], tuple[dict, int]]) -> tuple[dict, int]:
    """The results of one kind that a model gave and its card declares, by output name, and how many were dropped.
    clean reads them and counts what it could not read."""
    found, dropped = clean(raw)
    declared = {output.name for output in spec.outputs if output.kind == kind}
    kept = {name: value for name, value in found.items() if name in declared}
    return kept, dropped + len(found) - len(kept)


def beside(given: Mapping, spec: ModelSpec, shown: Shown) -> tuple[dict, list[str]]:
    """What a run's result holds beside the objects, and what the run says about what it dropped.

    For a model whose card declares outputs the result holds "labels" (inferra.labels) and "whole", whether the run
    covered the whole picture. It holds "areas", each output's map inside the region (inferra.areas.Areas, for the
    caller to pack), "numbers" (inferra.picture_numbers), "heat", as areas are (inferra.heat_maps), and "landmarks"
    in picture pixels (inferra.landmarks), when the model gave any that its card declares. A model without outputs keeps the result it always had.
    """
    result, warnings = {}, []
    if spec.outputs or given.get("labels") is not None:
        labels, dropped = declared_labels(given.get("labels"), spec)
        warnings += [_labels_warning(dropped)] if dropped else []
        if spec.outputs:
            result = {"labels": labels, "whole": shown.whole}
    if given.get("areas") is not None:
        maps, dropped = run_areas(given["areas"], spec, shown.box, shown.region)
        warnings += [_areas_warning(dropped)] if dropped else []
        result = {**result, **({"areas": maps} if maps else {})}
    if given.get("numbers") is not None:
        numbers, dropped = declared_of(given["numbers"], spec, NUMBER, clean_numbers)
        warnings += [_numbers_warning(dropped)] if dropped else []
        result = {**result, **({"numbers": numbers} if numbers else {})}
    if given.get("heat") is not None:
        heat, dropped = run_heat(given["heat"], spec, shown.box, shown.region)
        warnings += [_heat_warning(dropped)] if dropped else []
        result = {**result, **({"heat": heat} if heat else {})}
    if given.get("landmarks") is not None:
        landmarks, dropped = run_landmarks(given["landmarks"], spec, shown.box, shown.size)
        warnings += [_landmarks_warning(dropped)] if dropped else []
        result = {**result, **({"landmarks": landmarks} if landmarks else {})}
    return result, warnings
