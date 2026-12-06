"""How the built-in ONNX runner turns the network's output maps into objects.

centre_map: each pixel that is the largest within min_distance pixels and above the threshold is one
object at that pixel, scored with the map's value there. This is how centre-point models are read.
With an area channel, each peak also gets the box of a circle with the area of its share of that
channel's map (see inferra.onnx.areas); without one, it gets no box.
mask: each connected piece of pixels above the threshold, with at least min_area pixels, is one object
at the piece's centre of mass, with its mean value as the score and the box around the piece, or with
"box": "circle" the box of a circle with the piece's area. This is how segmentation models are read.
Pixels connect through their four sides, not their corners. Each piece also gets its outline, traced through
the centres of its edge pixels and simplified (inferra.outlines); a piece one pixel wide has none. The outline
is only drawn, so the centre, score and box are what they were before pieces had outlines.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from inferra.onnx.areas import circle_box, peak_areas
from inferra.onnx.pixels import to_picture
from inferra.outlines import made_outline, trace


@dataclass(frozen=True)
class Piece:
    """One connected piece of a mask, in network pixels.

    x, y is its centre of mass; box is [left, top, right, bottom] at the outer edges of its pixels; score is its
    mean value; area is its number of pixels; outline is its traced outer outline as an (n, 2) array of column and
    row indices, or None for a piece one pixel wide.
    """

    x: float
    y: float
    box: list[float]
    score: float
    area: int
    outline: np.ndarray | None = field(default=None, compare=False)


def probabilities(maps: np.ndarray, channel: int, activation: str) -> np.ndarray:
    """One channel of the output maps (C, H, W) after its activation, as float64.

    sigmoid turns one channel's logits into probabilities; softmax shares each pixel's probability out
    among all channels; none takes the values as they are.
    """
    if activation == "softmax":
        values = maps.astype(np.float64)
        shares = np.exp(values - values.max(axis=0))
        return shares[channel] / shares.sum(axis=0)
    values = maps[channel].astype(np.float64)
    if activation == "sigmoid":
        with np.errstate(over="ignore"):  # a very negative logit gives exp = inf and a probability of 0
            return 1.0 / (1.0 + np.exp(-values))
    return values


def _max_filter(values: np.ndarray, radius: int) -> np.ndarray:
    """The largest value within radius pixels of each pixel (a square window); beyond the edge counts as -inf."""
    out = values
    for axis in (0, 1):
        widths = [(radius, radius) if a == axis else (0, 0) for a in (0, 1)]
        padded = np.pad(out, widths, constant_values=-np.inf)
        out = np.lib.stride_tricks.sliding_window_view(padded, 2 * radius + 1, axis=axis).max(axis=-1)
    return out


def find_centres(prob: np.ndarray, threshold: float, min_distance: int) -> list[tuple[float, float, float]]:
    """(x, y, score) of each pixel that is the largest within min_distance pixels and above the threshold.

    Two equal neighbouring values are both kept, as a max-pool comparison keeps them.
    """
    peaks = (prob == _max_filter(prob, min_distance)) & (prob > threshold)
    ys, xs = np.nonzero(peaks)
    return [(float(x), float(y), float(prob[y, x])) for y, x in zip(ys, xs)]


def find_pieces(prob: np.ndarray, threshold: float, min_area: int) -> list[Piece]:
    """Each connected piece above the threshold with at least min_area pixels, with its traced outline."""
    count, labels, stats, centres = cv2.connectedComponentsWithStats((prob > threshold).astype(np.uint8), connectivity=4)
    areas = stats[:, cv2.CC_STAT_AREA]
    means = np.bincount(labels.ravel(), weights=prob.ravel(), minlength=count) / np.maximum(areas, 1)
    found = []
    for k in range(1, count):  # label 0 is everything below the threshold
        left, top, width, height = (int(v) for v in stats[k, :4])
        if areas[k] >= min_area:
            box = [left - 0.5, top - 0.5, left + width - 0.5, top + height - 0.5]
            # Only this piece's own pixels in its box, so a neighbour reaching into the box is not traced with it
            traced = trace(labels[top:top + height, left:left + width] == k)
            outline = None if traced is None else traced + (left, top)
            found.append(Piece(float(centres[k, 0]), float(centres[k, 1]), box, float(means[k]), int(areas[k]), outline))
    return found


def check_channels(decoders, count: int) -> None:
    """Refuse a decode entry that reads a channel the network's output, with count channels, does not have."""
    for index, decoder in enumerate(decoders):
        for key, channel in (("channel", decoder.channel), ("area_channel", decoder.area_channel)):
            if channel is not None and channel >= count:
                raise ValueError(f"onnx.decode[{index}] reads channel {channel} ({key}), but the network gives only "
                                 f"{count} output channels, numbered from 0")


def _centre_objects(maps: np.ndarray, prob: np.ndarray, decoder, ratio_x: float, ratio_y: float) -> list[dict]:
    """A centre_map entry's objects: one per peak, with a circle's box when an area channel sizes the peaks."""
    peaks = find_centres(prob, decoder.threshold, decoder.min_distance)
    found = [{"x": to_picture(x, ratio_x), "y": to_picture(y, ratio_y), "cls": decoder.cls, "score": score} for x, y, score in peaks]
    if decoder.area_channel is None:
        return found
    areas = peak_areas(probabilities(maps, decoder.area_channel, decoder.area_activation), peaks, decoder.area_threshold)
    return [{**obj, "box": circle_box(obj["x"], obj["y"], float(area), ratio_x, ratio_y)} for obj, area in zip(found, areas)]


def _picture_outline(outline: np.ndarray | None, ratio_x: float, ratio_y: float) -> list[list[float]] | None:
    """A piece's outline moved from network pixels into the picture's, as centres and boxes are, and simplified."""
    if outline is None:
        return None
    return made_outline(np.column_stack([(outline[:, 0] + 0.5) * ratio_x - 0.5, (outline[:, 1] + 0.5) * ratio_y - 0.5]))


def _piece_objects(prob: np.ndarray, decoder, ratio_x: float, ratio_y: float) -> list[dict]:
    """A mask entry's objects: one per piece, with the box around its pixels or around a circle of its area, and
    its outline when it has one."""
    found = []
    for piece in find_pieces(prob, decoder.threshold, decoder.min_area):
        centre_x, centre_y = to_picture(piece.x, ratio_x), to_picture(piece.y, ratio_y)
        left, top, right, bottom = piece.box
        box = (circle_box(centre_x, centre_y, piece.area, ratio_x, ratio_y) if decoder.box == "circle" else
               [to_picture(left, ratio_x), to_picture(top, ratio_y), to_picture(right, ratio_x), to_picture(bottom, ratio_y)])
        item = {"x": centre_x, "y": centre_y, "cls": decoder.cls, "score": piece.score, "box": box}
        outline = _picture_outline(piece.outline, ratio_x, ratio_y)
        found.append({**item, "outline": outline} if outline else item)
    return found


def decode_maps(maps: np.ndarray, decoders, ratio_x: float, ratio_y: float) -> list[dict]:
    """Every object the decode entries find in the output maps (C, H, W), in the picture's pixels.

    ratio_x and ratio_y are picture pixels per network pixel along each side.
    """
    check_channels(decoders, maps.shape[0])
    found: list[dict] = []
    for decoder in decoders:
        prob = probabilities(maps, decoder.channel, decoder.activation)
        found += (_centre_objects(maps, prob, decoder, ratio_x, ratio_y) if decoder.decoding == "centre_map"
                  else _piece_objects(prob, decoder, ratio_x, ratio_y))
    return found
