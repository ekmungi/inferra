"""The map a listed set keeps for a picture, areas or a heat map: found by the picture, the set and the output's
name, so that a request never names a path."""

from __future__ import annotations

import logging
from typing import NamedTuple

import numpy as np

from inferra.annotation_sets import SetIndex, read_document
from inferra.areas import load_map

log = logging.getLogger(__name__)


class StoredMap(NamedTuple):
    """A map as its file holds it, the picture pixels (x0, y0, x1, y1) it covers, and the set that keeps it."""

    array: np.ndarray
    extent: tuple[float, float, float, float]
    index: SetIndex


def stored_map(library, media_id: str, set_id: str, key: str, name: str) -> StoredMap | None:
    """The map that a listed set's document names under key, "areas" or "heat", and the output's name; None when the
    set holds none for the picture or the file cannot be read."""
    item = library.info(media_id)
    if item.kind == "video":
        return None
    index = next((s for s in library.listing(item.project).sets if s.id == set_id), None)
    path = index.file_for(item.name) if index is not None else None
    document = read_document(path) if path is not None else None
    named = document[key].get(name) if document is not None else None
    if named is None:
        return None
    try:
        array = load_map(path.parent / named["file"], palette=key == "areas")
    except ValueError as error:
        log.warning("%s", error)
        return None
    height, width = array.shape[:2]
    return StoredMap(array, (0.0, 0.0, width * named["scale"], height * named["scale"]), index)
