"""Heat maps: a strength for each pixel of a picture, such as how much a model looked at it or how sure it was there.

An output of the kind "heat" (inferra.outputs) holds strengths from 0, the weakest, to 255, the strongest; its card or
manifest may say which values the two ends stand for ("low", "high") and their "unit". A set's marks file names the
picture's heat file, an 8-bit grey PNG beside it, as it names an areas file (inferra.areas):

    "heat": {"attention": {"file": "slide-01.1.heat.png", "scale": 16}}

A model may give a heat map when it runs. Nothing scores a heat map: it shows where, not whether, the model is right.
"""

from __future__ import annotations

import base64
import io
import math
from collections.abc import Mapping

import numpy as np
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from PIL import Image

from inferra.area_results import RUN_SIDE, OutputName, SetId, cut_to
from inferra.areas import SHOWN_SIDE, Areas, Rectangle
from inferra.outputs import HEAT, Output
from inferra.stored_maps import stored_map

STRONGEST = 255  # the strongest value of an 8-bit grey picture


def strengths(given: object, output: Output) -> np.ndarray | None:
    """A model's map as strengths from 0 to 255, or None when it is no 2-D array of numbers.

    8-bit whole numbers are strengths already, and so is every whole number when the output declares no scale. Other
    numbers are read on the output's own scale, from its low to its high, 0 to 1 when it says none. A value beyond an end takes that end, and one that is not a number is the weakest.
    """
    try:
        array = np.asarray(given)
    except (TypeError, ValueError):  # rows of unequal length
        return None
    if array.ndim != 2 or array.size == 0 or array.dtype.kind not in "iubf":
        return None
    if array.dtype == np.uint8 or (array.dtype.kind in "iu" and output.low is None):
        return np.clip(array, 0, STRONGEST).astype(np.uint8)
    low, high = (0.0, 1.0) if output.low is None or array.dtype.kind == "b" else (output.low, output.high)
    share = (array.astype(np.float64) - low) / (high - low)
    return np.rint(STRONGEST * np.clip(np.nan_to_num(share, nan=0.0), 0, 1)).astype(np.uint8)


def run_heat(raw: object, spec, shown: Rectangle, region: Rectangle) -> tuple[dict[str, Areas], int]:
    """The heat maps a model gave for the picture it was shown, cut to the region, and how many were dropped: one
    the card declares no heat output for, and one that is no 2-D array of numbers."""
    if raw is None:
        return {}, 0
    if not isinstance(raw, Mapping):
        return {}, 1
    declared = {output.name: output for output in spec.outputs if output.kind == HEAT}
    maps = {name: strengths(given, declared[name]) for name, given in raw.items() if name in declared}
    kept = {name: cut_to(Areas(array, shown, ()), region) for name, array in maps.items() if array is not None}
    return kept, len(raw) - len(kept)


def shown_heat(array: np.ndarray, side: int | None = SHOWN_SIDE) -> bytes:
    """A heat map as an 8-bit grey PNG of at most side pixels along its longer side, None for every pixel. A pixel of
    a smaller map is the mean of those it stands for, so a small strong spot grows weaker and is not lost."""
    step = max(1, math.ceil(max(array.shape[:2]) / side)) if side else 1
    picture = Image.fromarray(np.ascontiguousarray(array, dtype=np.uint8), "L")
    out = io.BytesIO()
    (picture.reduce(step) if step > 1 else picture).save(out, "PNG")
    return out.getvalue()


def packed_heat(found: Areas, side: int | None = RUN_SIDE) -> dict:
    """A run's heat map as JSON carries it: its PNG in base64, and the region it covers as [x, y, width, height]."""
    x0, y0, x1, y1 = found.extent
    return {"png": base64.b64encode(shown_heat(found.array, side)).decode("ascii"), "region": [x0, y0, x1 - x0, y1 - y0]}


def with_heat(result: dict) -> dict:
    """A run's result with its heat maps packed for the page; a result without any is returned as it is."""
    if not result.get("heat"):
        return result
    return {**result, "heat": {name: packed_heat(found) for name, found in result["heat"].items()}}


def heat_routes(library) -> APIRouter:
    """The request that sends a set's heat map for one picture."""
    router = APIRouter()

    @router.get("/api/media/{media_id}/heat")
    def heat_picture(media_id: str, set: SetId, output: OutputName) -> Response:
        """The strengths as an 8-bit grey PNG, for a human set or a model's stored answers that the project lists."""
        found = stored_map(library, media_id, set, "heat", output)
        if found is None:
            raise HTTPException(404, "This set holds no such heat map for this picture.")
        return Response(shown_heat(found.array), media_type="image/png", headers={"Cache-Control": "no-cache"})

    return router
