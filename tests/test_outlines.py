"""Outline geometry: simplifying a ring to at most 200 points, checking outlines and boxes from other tools, ring
areas and tracing a mask's outline. Each bad input says in its test whether it is refused or repaired."""

import math
import time

import numpy as np
import pytest

from inferra.outlines import (MAX_POINTS, TOLERANCE, clean_box, clean_outline, largest_ring, made_outline, outline_box,
                              ring_area, simplify, trace)


def square_traced(side: int = 10) -> list[list[float]]:
    """The points a pixel-by-pixel trace gives along a square's edges, one per unit, starting at (0, 0)."""
    edges = [(i, 0) for i in range(side)] + [(side, i) for i in range(side)]
    edges += [(side - i, side) for i in range(side)] + [(0, side - i) for i in range(side)]
    return [[float(x), float(y)] for x, y in edges]


def circle(count: int, radius: float, centre: float = 0.0) -> list[list[float]]:
    """count points on a circle, as a list of [x, y] lists like a JSON file's."""
    angles = np.arange(count) * (2 * np.pi / count)
    return np.column_stack([centre + radius * np.cos(angles), centre + radius * np.sin(angles)]).tolist()


def area(points) -> float:
    """A ring's area by the shoelace formula, for checking a simplified shape against its original."""
    xy = np.asarray(points, dtype=float)
    return abs(float(np.dot(xy[:, 0], np.roll(xy[:, 1], -1)) - np.dot(xy[:, 1], np.roll(xy[:, 0], -1)))) / 2


# Simplifying

def test_a_square_traced_pixel_by_pixel_simplifies_to_its_corners():
    points = square_traced()
    assert len(points) == 40
    assert simplify(points) == [[0, 0], [10, 0], [10, 10], [0, 10]]


def test_points_further_than_the_tolerance_are_kept():
    def with_bump(depth: float) -> list[list[float]]:
        return [[0, 0], [50, -depth], [100, 0], [100, 50], [0, 50]]
    assert [50, -2] in simplify(with_bump(2))
    assert simplify(with_bump(0.5)) == [[0, 0], [100, 0], [100, 50], [0, 50]]
    assert TOLERANCE == 1.0


def test_a_long_outline_is_cut_to_at_most_200_points():
    kept = simplify(circle(5000, 2000))
    assert 3 <= len(kept) <= MAX_POINTS == 200
    assert all(abs(math.hypot(x, y) - 2000) < 0.01 for x, y in kept)  # every kept point is one of the circle's
    assert area(kept) == pytest.approx(math.pi * 2000 ** 2, rel=0.01)


def test_a_huge_ring_is_simplified_quickly():
    started = time.perf_counter()
    kept = clean_outline(circle(1_000_000, 50_000, centre=60_000))
    assert 3 <= len(kept) <= MAX_POINTS
    assert area(kept) == pytest.approx(math.pi * 50_000 ** 2, rel=0.01)
    assert time.perf_counter() - started < 10


def test_a_ring_simplified_away_to_a_line_gives_nothing():
    sliver = [[0, 0], [100, 0.4], [200, 0], [100, -0.4]]  # thinner than the tolerance all along
    assert simplify(sliver) is None


def test_simplify_refuses_what_clean_outline_refuses():
    assert simplify([[0, 0], [float("nan"), 1], [2, 2]]) is None
    assert simplify("x") is None


# Checking outlines from files and models

def test_a_ring_written_with_its_first_point_again_is_read_once():
    ring = [[0, 0], [10, 0], [10, 10], [0, 10]]
    assert clean_outline(ring + [ring[0]]) == clean_outline(ring) == ring


@pytest.mark.parametrize("raw", [
    [[0, 0], [1, 1]],  # two points enclose nothing
    [[0, 0], [1, "a"], [2, 2]],  # a coordinate that is text
    [[0, 0], [1, "1"], [2, 2]],  # a number written as text is refused too: coordinates are JSON numbers
    [[0, 0], [float("nan"), 1], [2, 2]],
    [[0, 0], [float("inf"), 1], [2, 2]],
    [[0, 0], [1, True], [2, 2]],  # true is not a number, though Python counts it as 1
    [[0, 0], [1], [2, 2]],  # a point with one number
    [[0, 0], None, [2, 2]],
    ["0,0", "1,0", "0,1"],  # points written as text
    [0, 0, 10, 0, 0, 10],  # a flat list of numbers is not a list of points
    [[0, 0], [1, 1], [2, 2]],  # every point on one line: no area
    [[5, 5], [5, 5], [5, 5]],  # one point repeated
    [[0, 0], [0, 0], [3, 3], [3, 3]],  # repeated points that leave only two
    [[0, 0], [1e12, 0], [0, 1]],  # beyond any picture
    [],
    "x",
    {"x": 1},
    None,
])
def test_a_malformed_outline_is_refused(raw):
    assert clean_outline(raw) is None


def test_repeated_neighbouring_points_are_removed():
    assert clean_outline([[0, 0], [0, 0], [10, 0], [10, 0], [0, 10], [0, 0]]) == [[0, 0], [10, 0], [0, 10]]


def test_a_self_touching_ring_is_kept_as_it_is():
    # two squares meeting at one corner: the ring passes (5, 5) twice. It draws as it is, and an object's centre
    # never comes from its outline, so nothing needs repairing.
    ring = [[0, 0], [5, 0], [5, 5], [10, 5], [10, 10], [5, 10], [5, 5], [0, 5]]
    assert clean_outline(ring) == ring
    bow_tie = [[0, 0], [10, 10], [10, 0], [0, 10]]  # crossing itself
    assert clean_outline(bow_tie) == bow_tie


def test_an_outline_keeps_its_points_up_to_200_and_reads_the_same_twice():
    ring = circle(150, 30, centre=100)  # points closer together than a tolerance would keep
    cleaned = clean_outline(ring)
    assert len(cleaned) == 150 and clean_outline(cleaned) == cleaned
    long = clean_outline(circle(500, 30, centre=100))
    assert len(long) <= MAX_POINTS and clean_outline(long) == long


def test_outline_points_are_rounded_and_a_third_number_is_ignored():
    assert clean_outline([[0.123, 0.456, 7], [10, 0, 7], [0, 10, 7]]) == [[0.12, 0.46], [10, 0], [0, 10]]


def test_an_array_of_traced_points_is_an_outline():
    assert clean_outline(np.array([[2, 4], [2, 6], [4, 6], [4, 4]], dtype=np.int32)) == [[2, 4], [2, 6], [4, 6], [4, 4]]
    assert clean_outline(np.array([[0, 0], [1, np.nan], [2, 2]])) is None


def test_an_outline_with_more_than_a_million_points_is_refused():
    assert clean_outline(circle(1_000_001, 50_000, centre=60_000)) is None  # a good ring, just too many points


# Boxes

def test_a_box_needs_four_numbers_with_a_size():
    assert clean_box([0, 0, 0, 5]) is None  # no width
    assert clean_box([0, 5, 5, 5]) is None  # no height
    assert clean_box([1, 2, 3]) is None
    assert clean_box([1, 2, 3, 4, 5]) is None
    assert clean_box([1, 2, 3, 4]) == [1, 2, 3, 4]
    assert clean_box((1.234, 2, 3, 4.567)) == [1.23, 2, 3, 4.57]


def test_a_box_with_its_corners_swapped_is_put_right():
    assert clean_box([30, 40, 10, 20]) == [10, 20, 30, 40]
    assert clean_box([10, 40, 30, 20]) == [10, 20, 30, 40]


@pytest.mark.parametrize("raw", [["0", "0", "1", "1"], [0, 0, float("nan"), 1], [0, 0, float("inf"), 1],
                                 [False, 0, 1, 1], [0, 0, [1], 1], "0 0 1 1", {"x0": 0}, None, 5])
def test_a_box_that_is_not_four_numbers_is_refused(raw):
    assert clean_box(raw) is None


def test_an_outlines_box_holds_all_its_points():
    assert outline_box([[0, 5], [20, 0], [12, 20]]) == [0, 0, 20, 20]


# Areas and the largest ring

def test_a_ring_has_the_same_area_whichever_way_it_runs():
    ring = [[0, 0], [10, 0], [10, 10], [0, 10]]
    assert ring_area(ring) == ring_area(ring[::-1]) == ring_area(ring + [ring[0]]) == 100


def test_a_ring_that_cannot_be_read_has_no_area():
    assert ring_area([[0, 0], [1, "a"], [2, 2]]) == 0
    assert ring_area("x") == 0


def test_the_largest_ring_is_chosen_and_broken_ones_are_passed_over():
    small = [[0, 0], [2, 0], [2, 2], [0, 2]]
    large = [[10, 10], [20, 10], [20, 20], [10, 20]]
    assert largest_ring([small, large]) is large
    assert largest_ring([[[0, 0], [1, "a"], [2, 2]], small]) is small
    assert largest_ring([]) is None
    assert largest_ring([[[0, 0], [1, 1]]]) is None


# Tracing masks

def test_a_traced_block_follows_its_pixels():
    mask = np.zeros((12, 10), dtype=bool)
    mask[4:7, 2:5] = True  # 3 x 3 pixels at column 2, row 4
    points = trace(mask)
    assert points.shape[1] == 2
    assert points.min(axis=0).tolist() == [2, 4] and points.max(axis=0).tolist() == [4, 6]


def test_a_single_pixel_has_no_outline():
    mask = np.zeros((5, 5), dtype=np.uint8)
    mask[2, 2] = 1
    assert trace(mask) is None
    mask[2, :] = 1  # a line one pixel wide has no inside either
    assert trace(mask) is None


def test_an_empty_mask_has_no_outline():
    assert trace(np.zeros((5, 5), dtype=bool)) is None
    assert trace(np.zeros((0, 0), dtype=bool)) is None


def test_the_largest_piece_of_a_mask_is_traced():
    mask = np.zeros((20, 20), dtype=np.uint16)
    mask[1:3, 1:3] = 300  # a label above 255 still counts as set
    mask[10:18, 5:15] = 300
    points = trace(mask)
    assert points.min(axis=0).tolist() == [5, 10] and points.max(axis=0).tolist() == [14, 17]


def test_a_mask_must_be_two_dimensional():
    with pytest.raises(ValueError):
        trace(np.zeros((2, 2, 2), dtype=bool))


def test_an_object_too_small_to_simplify_keeps_the_outline_it_was_given():
    tiny = [[0, 0], [1, 0], [1, 1], [0, 1]]  # no corner is further than the tolerance from the others
    assert simplify(tiny) is None and made_outline(tiny) == [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
    assert made_outline(square_traced()) == [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]]
    assert made_outline([[0, 0], [1, 1]]) is None


def comb(teeth: int, depth: float) -> list[list[float]]:
    """A long thin ring whose edges zigzag depth pixels either side of the line through its two ends: at the
    tolerance every tooth is kept, at twice the tolerance none is."""
    top = [[0.0, 0.0]] + [[x, depth if x % 2 else 0.3] for x in range(1, teeth)] + [[float(teeth), 0.0]]
    bottom = [[x, -depth if x % 2 else -0.3] for x in range(teeth - 1, 0, -1)]
    return top + bottom


def test_a_comb_that_jumps_past_200_points_to_none_keeps_an_outline_of_3_to_200_points():
    ring = comb(300, 1.5 * TOLERANCE)
    found = simplify(ring)
    assert found is not None and 3 <= len(found) <= MAX_POINTS
    assert len(made_outline(ring)) <= MAX_POINTS


def test_a_comb_no_tolerance_can_bring_to_200_points_is_thinned_evenly(monkeypatch):
    import inferra.outlines as outlines

    monkeypatch.setattr(outlines, "BISECTION_STEPS", 0)  # no tolerance in between is tried
    found = simplify(comb(300, 1.5 * TOLERANCE))
    assert found is not None and len(found) == MAX_POINTS
