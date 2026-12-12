"""How the built-in ONNX runner reads output maps into objects, tested on hand-made maps without a network.

Mask pieces carry their traced outline. The centres, classes, scores and boxes every decoder gave before outlines
were added are pinned in decoder_golden, so the matches and counts of existing models cannot change.
"""

import numpy as np
import pytest

from decoder_golden import EXPECTED
from inferra.onnx.decoding import Piece, decode_maps, find_pieces
from inferra.onnx.settings import Decoder
from inferra.outlines import MAX_POINTS, outline_box

FIELDS = ("x", "y", "cls", "score", "box")  # what objects held before outlines
DECODERS = (Decoder("a", 0, "mask", threshold=0.5, min_area=1),
            Decoder("b", 0, "mask", activation="sigmoid", threshold=0.6, min_area=3, box="circle"),
            Decoder("c", 1, "centre_map", threshold=0.5, min_distance=1, area_channel=2),
            Decoder("d", 1, "centre_map", threshold=0.5, min_distance=2))


def output_maps() -> np.ndarray:
    """Three output channels (3, 24, 32): pieces in channel 0, peaks in channel 1 and an area map in channel 2."""
    maps = np.zeros((3, 24, 32), np.float32)
    maps[0, 2:6, 2:4] = 0.9
    maps[0, 5:7, 4:9] = 0.7  # with the block above, an L shape
    maps[0, 10, 10] = 0.8  # a one-pixel speck
    maps[0, 12:19, 14:21] = 0.6
    maps[0, 14:17, 16:19] = 0.0  # a square ring with a hole
    maps[0, 3, 25], maps[0, 4, 26] = 0.95, 0.85  # two pixels touching at a corner: two pieces
    maps[0, 20:23, 3:12] = np.linspace(0.55, 1.0, 9)  # a bar whose values rise to the right
    for x, y, value in [(5, 5, 0.9), (6, 6, 0.8), (20, 15, 0.7), (28, 20, 0.95), (12, 3, 0.6)]:
        maps[1, y, x] = value
    maps[2, 3:9, 3:9] = maps[2, 13:18, 18:23] = 1.0
    return maps


@pytest.mark.parametrize("ratio", list(EXPECTED))
def test_the_decoders_give_the_same_centres_classes_scores_and_boxes_as_before(ratio):
    pytest.importorskip("scipy")  # the area decoder needs it, and it comes only with the onnx extra
    found = decode_maps(output_maps(), DECODERS, *ratio)
    assert [{key: o[key] for key in FIELDS if key in o} for o in found] == EXPECTED[ratio]
    assert all(set(o) <= {*FIELDS, "outline"} for o in found)


def test_mask_pieces_carry_their_traced_outline_and_peaks_carry_none():
    pytest.importorskip("scipy")  # DECODERS holds the area decoder
    found = decode_maps(output_maps(), DECODERS, 1.0, 1.0)
    for o in found:
        if o["cls"] in ("c", "d"):
            assert "outline" not in o
        elif "outline" in o:
            x0, y0, x1, y1 = outline_box(o["outline"])
            if o["cls"] == "a":  # the box lies on the pixels' outer edges, the outline through their centres
                assert [x0, y0, x1, y1] == pytest.approx([v + d for v, d in zip(o["box"], (0.5, 0.5, -0.5, -0.5))])


def test_an_outline_follows_its_piece_rather_than_its_box():
    ell = np.zeros((1, 30, 30), np.float32)
    ell[0, 2:26, 2:10] = ell[0, 18:26, 2:26] = 1.0  # an L whose arms are 8 pixels wide
    (found,) = decode_maps(ell, DECODERS[:1], 1.0, 1.0)
    # through the edge pixels' centres; the inner corner's one diagonal step is less than a pixel off its line
    assert sorted(map(tuple, found["outline"])) == [(2, 2), (2, 25), (9, 2), (10, 18), (25, 18), (25, 25)]


def test_a_piece_of_one_pixel_or_one_line_has_no_outline():
    found = decode_maps(output_maps(), DECODERS[:1], 1.0, 1.0)
    specks = [o for o in found if o["box"][2] - o["box"][0] == 1]
    assert len(specks) == 3 and not any("outline" in o for o in specks)
    line = np.zeros((1, 9, 9), np.float32)
    line[0, 4, 1:8] = 1.0
    assert "outline" not in decode_maps(line, DECODERS[:1], 1.0, 1.0)[0]


def test_a_two_by_two_piece_keeps_its_four_corners():
    square = np.zeros((1, 6, 6), np.float32)
    square[0, 2:4, 2:4] = 1.0
    (found,) = decode_maps(square, DECODERS[:1], 1.0, 1.0)
    assert sorted(map(tuple, found["outline"])) == [(2, 2), (2, 3), (3, 2), (3, 3)]


def test_an_outline_is_given_in_the_pictures_pixels():
    block = np.zeros((1, 10, 10), np.float32)
    block[0, 2:5, 3:7] = 1.0  # columns 3 to 6, rows 2 to 4
    (found,) = decode_maps(block, DECODERS[:1], 2.0, 3.0)
    # network pixel centre c lies at (c + 0.5) x ratio - 0.5 in the picture, as the centre and the box do
    assert outline_box(found["outline"]) == pytest.approx([6.5, 7.0, 12.5, 13.0])


def test_a_ragged_piece_keeps_at_most_200_points():
    rows, cols = np.mgrid[0:700, 0:700] - 350
    radius = 300 + 4 * np.sin(97 * np.arctan2(rows, cols))  # a disc whose edge waves 97 times
    disc = (np.hypot(rows, cols) <= radius).astype(np.float32)[None]
    (found,) = decode_maps(disc, DECODERS[:1], 1.0, 1.0)
    assert 3 <= len(found["outline"]) <= MAX_POINTS


def test_find_pieces_gives_each_piece_with_its_outline_in_network_pixels():
    pieces = find_pieces(output_maps()[0], 0.5, 1)
    assert all(isinstance(p, Piece) for p in pieces) and len(pieces) == 6
    ring = next(p for p in pieces if p.area == 40)
    assert (ring.x, ring.y, ring.box) == (17.0, 15.0, [13.5, 11.5, 20.5, 18.5])
    assert ring.outline.min(axis=0).tolist() == [14, 12] and ring.outline.max(axis=0).tolist() == [20, 18]
    assert next(p for p in pieces if p.area == 1).outline is None
