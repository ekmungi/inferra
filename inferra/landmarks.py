"""The landmarks of a picture: for each named output, the places of points that each have a name, such as a wrist.

An output of the kind "landmarks" (inferra.outputs) declares its points in order. A marks file may hold their places,
in picture pixels as every object's are, for a person's annotations and a model's answers alike:

    "landmarks": {"hand": {"wrist": [120.5, 88.0], "thumb tip": [64.0, 31.5], "index tip": null}}

A point that is null or not named has no place: a person did not mark it, or the model did not find it.
"""

from __future__ import annotations

from collections.abc import Mapping

from inferra.json_files import real_number
from inferra.outputs import CLASSES_MAX, LANDMARKS, NAME_MAX, Output, clean_named

PLACE_MAX = 1e7  # pixels from the picture's corner: far beyond any slide, so a place farther away is a mistake
Places = dict[str, list[float]]  # a point's name and its [x, y]


def _place(raw: object) -> list[float] | None:
    """A point's [x, y], given as such or as {"x", "y"}; None for anything else."""
    if isinstance(raw, Mapping):
        raw = [raw.get("x"), raw.get("y")]
    try:
        x, y = raw
    except (TypeError, ValueError):
        return None
    found = [real_number(x), real_number(y)]
    return None if any(value is None or abs(value) > PLACE_MAX for value in found) else found


def clean_landmarks(raw: object) -> tuple[dict[str, Places], int]:
    """The landmarks read from a file or a model, {output name: {point: [x, y]}}, and how many outputs and points
    could not be read. A point without a place is left out and is no fault."""
    unread = 0

    def points(given: object) -> Places | None:
        """The places of one output's points; None when it is no mapping."""
        nonlocal unread
        if not isinstance(given, Mapping):
            return None
        kept = {}
        for name, raw_place in list(given.items())[:CLASSES_MAX]:
            if raw_place is None:
                continue
            place = _place(raw_place)
            if place is None or not isinstance(name, str) or not name:
                unread += 1
            else:
                kept[name[:NAME_MAX]] = place
        unread += max(0, len(given) - CLASSES_MAX)
        return kept

    found, unread_outputs = clean_named(raw, points)
    return found, unread_outputs + unread


def run_landmarks(raw: object, spec, box: tuple[float, float, float, float],
                  size: tuple[int, int]) -> tuple[dict[str, Places], int]:
    """The landmarks a model gave that its card declares, in picture pixels, and how many outputs and points were
    dropped: those the card does not declare and those that cannot be read.

    box is the part (x0, y0, x1, y1) of the picture that the model was shown, as an image of size (width, height).
    """
    found, dropped = clean_landmarks(raw)
    declared: dict[str, Output] = {output.name: output for output in spec.outputs if output.kind == LANDMARKS}
    across, down = (box[2] - box[0]) / size[0], (box[3] - box[1]) / size[1]
    kept = {}
    for name, points in found.items():
        if name not in declared:
            dropped += 1
            continue
        known = {point: place for point, place in points.items() if point in declared[name].points}
        dropped += len(points) - len(known)
        kept[name] = {point: [round(box[0] + x * across, 2), round(box[1] + y * down, 2)] for point, (x, y) in known.items()}
    return kept, dropped
