"""Areas for the page: a model's areas from a run, their comparison with each set's areas, and the map of a
set sent as a picture.

A model whose card declares an output of the kind "areas" may give, beside its objects, a map of class numbers
for the picture it was shown (inferra.detection). The run keeps the part of the map that lies in the region;
this module compares it with the areas of the same name in every human set of the picture (inferra.areas) and
packs it for the page as a small PNG. A set's own map, a person's or a model's stored one, is sent by the
request below; the page names the set by its id and never a path.
"""

from __future__ import annotations

import base64
import logging
from collections.abc import Mapping, Sequence
from typing import Annotated

import numpy as np
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from inferra.areas import Areas, Rectangle, compare, grid_shape, sample, shown_png
from inferra.outputs import AREAS

log = logging.getLogger(__name__)

RUN_SIDE = 1024  # pixels along the longer side of a run's map as the page gets it
SetId = Annotated[str, Query(min_length=1, max_length=40)]
OutputName = Annotated[str, Query(min_length=1, max_length=80)]


def cut_to(whole: Areas, region: Rectangle) -> Areas:
    """The part of a map of the picture a model was shown that lies in the region, as fine as the model gave it."""
    rows, columns = whole.array.shape[:2]
    shown = whole.extent
    inside = (max(1, round(rows * (region[3] - region[1]) / (shown[3] - shown[1]))),
              max(1, round(columns * (region[2] - region[0]) / (shown[2] - shown[0]))))
    return Areas(sample(whole, region, inside), region, whole.classes)


def run_areas(raw: object, spec, shown: Rectangle, region: Rectangle) -> tuple[dict[str, Areas], int]:
    """The areas a model gave for the picture it was shown, cut to the region, and how many were dropped.

    raw maps an output's name to a map of class numbers of any size, which covers the rectangle shown. A map is
    dropped when the card declares no areas output of its name or when it is not a 2-D array of numbers; a class
    number the card has no class for becomes 0, no class.
    """
    declared = {output.name: output.classes for output in spec.outputs if output.kind == AREAS}
    if raw is None:
        return {}, 0
    if not isinstance(raw, Mapping):
        return {}, 1
    kept, dropped = {}, 0
    for name, given in raw.items():
        try:
            array = np.asarray(given)
            usable = name in declared and array.ndim == 2 and array.size > 0 and array.dtype.kind in "iub"
        except (TypeError, ValueError):
            usable = False
        if not usable:
            dropped += 1
            continue
        numbers = np.where((array >= 0) & (array <= len(declared[name])), array, 0).astype(np.uint8)
        kept[name] = cut_to(Areas(numbers, shown, declared[name]), region)
    return kept, dropped


def _cell(found: Areas) -> float:
    """How many picture pixels one pixel of a map covers, along its finer direction."""
    height, width = found.array.shape[:2]
    return min((found.extent[2] - found.extent[0]) / width, (found.extent[3] - found.extent[1]) / height)


def compared(answer: Areas, reference: Areas, region: Rectangle) -> dict:
    """A model's areas compared with a set's areas inside a region, on a grid as fine as the finer of the two
    maps, so that every pixel of it counts and the scores are of areas (inferra.areas.compare); a region of
    more than the grid's points a side is sampled. A map whose classes nobody declared takes the other map's
    names for its numbers, because its own "class 1" and so on would match nothing."""
    shape = grid_shape(region, max(min(_cell(answer), _cell(reference)), 1e-9))
    reference_classes = reference.classes if reference.named or not answer.named else answer.classes
    answer_classes = answer.classes if answer.named or not reference.named else reference.classes
    return compare(sample(reference, region, shape), reference_classes, sample(answer, region, shape), answer_classes)


def area_scores(answers: Mapping[str, Areas], references: Mapping[str, Mapping[str, Areas]], region: Rectangle) -> dict:
    """{set id: {output name: comparison}} for every set that holds areas of the name of one of the answers."""
    return {set_id: {name: compared(answers[name], held[name], region) for name in answers if name in held}
            for set_id, held in references.items()}


def packed(found: Areas, side: int | None = RUN_SIDE) -> dict:
    """A run's map as JSON carries it: the PNG of its class numbers in base64, the region it covers as
    [x, y, width, height], and its classes. side limits the picture's longer side; None keeps every pixel."""
    x0, y0, x1, y1 = found.extent
    png = shown_png(found.array, side) if side else shown_png(found.array, max(found.array.shape))
    return {"png": base64.b64encode(png).decode("ascii"), "region": [x0, y0, x1 - x0, y1 - y0],
            "classes": list(found.classes)}


def with_areas(result: dict, references: Mapping[str, Mapping[str, Areas]]) -> dict:
    """A run's result with its areas packed for the page and, in each set's scores, their comparison with that
    set's areas under "areas". A result without areas is returned as it is; the result given is not changed."""
    answers = result.get("areas")
    if not answers:
        return result
    x, y, w, h = result["region"]
    scores = area_scores(answers, references, (x, y, x + w, y + h))
    merged = {set_id: {**found, "areas": scores.get(set_id, {})} for set_id, found in result.get("scores", {}).items()}
    return {**result, "areas": {name: packed(found) for name, found in answers.items()}, "scores": merged}


def set_references(library, media_id: str, sets: Sequence[Mapping]) -> dict[str, dict[str, Areas]]:
    """{set id: {output name: Areas}} for the areas of a picture in each of the sets given, as
    inferra.library.Library.annotations lists them; a map that cannot be read is left out."""
    found = {}
    for held in sets:
        maps = {name: library.areas_of(media_id, held["id"], name) for name in held.get("areas", {})}
        found[held["id"]] = {name: areas for name, areas in maps.items() if areas is not None}
    return found


def area_routes(library) -> APIRouter:
    """The request that sends a set's areas for one picture as a picture of class numbers."""
    router = APIRouter()

    @router.get("/api/media/{media_id}/areas")
    def areas_picture(media_id: str, set: SetId, output: OutputName) -> Response:
        """The map as an 8-bit grey PNG, for a human set or a model's stored answers that the project lists."""
        found = library.areas_of(media_id, set, output)
        if found is None:
            raise HTTPException(404, "This set holds no such areas for this picture.")
        return Response(shown_png(found.array), media_type="image/png", headers={"Cache-Control": "no-cache"})

    return router
