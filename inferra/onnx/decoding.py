"""How the built-in ONNX runner turns the network's output maps into objects.

centre_map: each pixel that is the largest within min_distance pixels and above the threshold is one
object at that pixel, scored with the map's value there. This is how centre-point models are read.
mask: each connected piece of pixels above the threshold, with at least min_area pixels, is one object
at the piece's centre of mass, with the box around the piece and its mean value as the score. This is
how segmentation models are read. Pixels connect through their four sides, not their corners.
"""

from __future__ import annotations

import cv2
import numpy as np

from inferra.onnx.pixels import to_picture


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


def find_pieces(prob: np.ndarray, threshold: float, min_area: int) -> list[tuple[float, float, list[float], float]]:
    """(x, y, box, score) of each connected piece above the threshold with at least min_area pixels.

    x, y is the piece's centre of mass; box is [left, top, right, bottom] at the outer edges of its pixels.
    """
    count, labels, stats, centres = cv2.connectedComponentsWithStats((prob > threshold).astype(np.uint8), connectivity=4)
    areas = stats[:, cv2.CC_STAT_AREA]
    means = np.bincount(labels.ravel(), weights=prob.ravel(), minlength=count) / np.maximum(areas, 1)
    found = []
    for k in range(1, count):  # label 0 is everything below the threshold
        left, top, width, height = (int(v) for v in stats[k, :4])
        if areas[k] >= min_area:
            box = [left - 0.5, top - 0.5, left + width - 0.5, top + height - 0.5]
            found.append((float(centres[k, 0]), float(centres[k, 1]), box, float(means[k])))
    return found


def _check_channel(maps: np.ndarray, decoder, index: int) -> None:
    """Refuse a decode entry that reads a channel the output does not have."""
    if decoder.channel >= maps.shape[0]:
        raise ValueError(f"onnx.decode[{index}] reads channel {decoder.channel}, but the network gives only "
                         f"{maps.shape[0]} output channels, numbered from 0")


def decode_maps(maps: np.ndarray, decoders, ratio_x: float, ratio_y: float) -> list[dict]:
    """Every object the decode entries find in the output maps (C, H, W), in the picture's pixels.

    ratio_x and ratio_y are picture pixels per network pixel along each side.
    """
    found: list[dict] = []
    for index, decoder in enumerate(decoders):
        _check_channel(maps, decoder, index)
        prob = probabilities(maps, decoder.channel, decoder.activation)
        if decoder.decoding == "centre_map":
            found += [{"x": to_picture(x, ratio_x), "y": to_picture(y, ratio_y), "cls": decoder.cls, "score": score}
                      for x, y, score in find_centres(prob, decoder.threshold, decoder.min_distance)]
            continue
        for x, y, (left, top, right, bottom), score in find_pieces(prob, decoder.threshold, decoder.min_area):
            box = [to_picture(left, ratio_x), to_picture(top, ratio_y), to_picture(right, ratio_x), to_picture(bottom, ratio_y)]
            found.append({"x": to_picture(x, ratio_x), "y": to_picture(y, ratio_y), "cls": decoder.cls, "score": score, "box": box})
    return found
