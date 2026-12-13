"""How much two objects' shapes overlap, and a model's objects paired with marks by that overlap."""

from __future__ import annotations

import pytest

from inferra import overlap
from inferra.overlap import SHARE, TooMany, has_shape, iou, pair_by_overlap, score_overlap
from inferra.scoring import score, scored


def box(x0, y0, x1, y1, cls="cell", **more):
    """An object with a box, its centre in the middle."""
    return {"x": (x0 + x1) / 2, "y": (y0 + y1) / 2, "cls": cls, "box": [x0, y0, x1, y1], **more}


def outlined(x0, y0, x1, y1, cls="cell"):
    """An object whose outline is the rectangle's four corners."""
    return {"x": (x0 + x1) / 2, "y": (y0 + y1) / 2, "cls": cls, "outline": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]}


def test_two_boxes_overlap_by_their_exact_share():
    assert iou(box(0, 0, 10, 10), box(5, 0, 15, 10)) == pytest.approx(1 / 3)
    assert iou(box(0, 0, 10, 10), box(0, 0, 10, 10)) == 1.0
    assert iou(box(0, 0, 10, 10), box(10, 0, 20, 10)) == 0.0
    assert iou(box(0, 0, 10, 10), box(40, 40, 50, 50)) == 0.0


def test_outlines_overlap_by_about_their_share_whatever_their_size():
    for size in (4, 10, 4000):  # a small shape is drawn as finely as a large one
        assert iou(outlined(0, 0, size, size), outlined(0, 0, size, size)) > 0.97
        assert iou(outlined(0, 0, size, size), outlined(size / 2, 0, size * 1.5, size)) == pytest.approx(1 / 3, abs=0.03)
    assert iou(outlined(0, 0, 10, 10), box(5, 0, 15, 10)) == pytest.approx(1 / 3, abs=0.03)
    triangle = {"x": 3, "y": 3, "cls": "cell", "outline": [[0, 0], [10, 0], [0, 10]]}
    assert iou(triangle, box(0, 0, 10, 10)) == pytest.approx(0.5, abs=0.03)


def test_an_object_without_an_outline_or_a_box_has_no_shape():
    assert has_shape(box(0, 0, 1, 1)) and has_shape(outlined(0, 0, 1, 1)) and not has_shape({"x": 1, "y": 1, "cls": "a"})
    assert iou({"x": 1, "y": 1, "cls": "a"}, box(0, 0, 2, 2)) == 0.0


def test_an_object_far_too_large_pairs_by_distance_and_not_by_overlap():
    marks, found = [box(0, 0, 10, 10)], [box(-5, -5, 15, 15)]  # the same centre, four times the area
    assert score(marks, found, ["cell"], 10.0)["rows"][-1]["paired"] == 1
    compared = score_overlap(marks, found, ["cell"])
    assert compared["rows"][-1]["paired"] == 0 and compared["mark_paired"] == [False] and compared["object_paired"] == [False]
    assert compared["share"] == SHARE == 0.5


def test_pairs_are_made_one_to_one_with_the_largest_overlap_first():
    marks = [box(0, 0, 10, 10), box(20, 0, 30, 10)]
    found = [box(1, 0, 11, 10), box(0, 0, 10, 10), box(40, 40, 50, 50)]  # two on the first mark, one on nothing
    mark_ok, object_ok, overlaps = pair_by_overlap(marks, found, SHARE, by_class=False)
    assert mark_ok == [True, False] and object_ok == [False, True, False]
    assert overlaps == [1.0, None]


def test_an_overlap_below_the_share_does_not_pair_and_the_share_itself_does():
    mark = box(0, 0, 10, 10)
    assert pair_by_overlap([mark], [box(5, 0, 15, 10)], SHARE, False)[0] == [False]  # a third
    assert pair_by_overlap([mark], [box(0, 0, 10, 20)], SHARE, False)[0] == [True]  # exactly a half


def test_scores_by_overlap_give_each_class_its_mean_overlap_and_panoptic_quality():
    marks = [box(0, 0, 10, 10, "a"), box(20, 0, 30, 10, "a"), box(0, 20, 10, 30, "b")]
    found = [box(0, 0, 10, 10, "a"), box(20, 0, 30, 8, "a", score=0.9), box(0, 20, 10, 30, "a"), box(50, 50, 60, 60, "b")]
    compared = score_overlap(marks, found, ["a", "b"])
    rows = {row["name"]: row for row in compared["rows"]}
    assert compared["by_class"] is True and list(rows) == ["a", "b", "all"]
    assert (rows["a"]["marked"], rows["a"]["found"], rows["a"]["paired"]) == (2, 3, 2)
    assert rows["a"]["overlap"] == pytest.approx(0.9) and rows["a"]["pq"] == pytest.approx(1.8 / 2.5)
    assert (rows["b"]["paired"], rows["b"]["overlap"], rows["b"]["pq"]) == (0, None, 0.0)
    assert rows["all"]["paired"] == 2 and rows["all"]["f1"] == pytest.approx(4 / 7)
    assert rows["all"]["pq"] == pytest.approx(1.8 / 3.5)


def test_a_class_the_model_does_not_know_pairs_whatever_the_class():
    compared = score_overlap([box(0, 0, 10, 10, "odd")], [box(0, 0, 10, 10, "a")], ["a"])
    assert compared["by_class"] is False and [row["name"] for row in compared["rows"]] == ["all"]
    assert compared["rows"][0]["paired"] == 1


def test_there_is_no_overlap_score_when_a_mark_or_an_object_has_no_shape():
    point = {"x": 5, "y": 5, "cls": "cell"}
    assert score_overlap([point], [box(0, 0, 10, 10)], ["cell"]) is None
    assert score_overlap([box(0, 0, 10, 10)], [point], ["cell"]) is None
    assert score_overlap([], [], ["cell"])["rows"][-1]["pq"] is None


def test_a_run_is_scored_both_ways_and_the_distance_scores_stay_as_they_were():
    marks = [box(0, 0, 10, 10), box(100, 100, 110, 110), box(500, 500, 510, 510)]  # the last is outside the region
    found = [box(-5, -5, 15, 15), box(100, 100, 110, 111)]
    document = {"id": "s1", "marks": marks, "distance": 10.0, "labels": {}}
    result = scored({"objects": found, "region": [0, 0, 200, 200]}, [document], ["cell"])["scores"]["s1"]
    before = score(marks[:2], found, ["cell"], 10.0)
    assert result["rows"] == before["rows"] and result["paired"] == [True, True] and result["in_region"] == [0, 1]
    assert result["overlap"]["rows"][-1]["paired"] == 1
    assert result["overlap"]["mark_paired"] == [False, True] and result["overlap"]["paired"] == [False, True]
    points = {"id": "s2", "marks": [{"x": 5, "y": 5, "cls": "cell"}], "distance": 10.0, "labels": {}}
    without = scored({"objects": found, "region": [0, 0, 200, 200]}, [points], ["cell"])["scores"]["s2"]
    assert without["overlap"] is None and without["no_overlap"] == "shapes" and result["no_overlap"] == ""


def test_a_pair_whose_rectangles_share_too_little_is_never_filled(monkeypatch):
    """Two long thin outlines that cross share a small square: their rectangles rule the pair out, so the costly
    filling is not done; a pair that could reach one half is still filled."""
    filled = []
    monkeypatch.setattr(overlap, "_filled", lambda *args: filled.append(1) or overlap.np.zeros((2, 2), dtype=bool))
    across, down = outlined(0, 40, 100, 60), outlined(40, 0, 60, 100)
    assert pair_by_overlap([across], [down], SHARE, False)[0] == [False] and filled == []
    pair_by_overlap([across], [outlined(0, 40, 100, 61)], SHARE, False)
    assert len(filled) == 2


def test_shapes_stacked_on_one_place_are_not_compared_by_overlap_and_the_result_says_why(monkeypatch):
    monkeypatch.setattr(overlap, "FILLED_MAX", 50)
    stack = [outlined(0, 0, 10, 10) for _ in range(8)]  # 64 pairs to fill, above the limit set here
    with pytest.raises(TooMany):
        score_overlap(stack, stack, ["cell"])
    document = {"id": "s1", "marks": stack, "distance": 10.0, "labels": {}}
    result = scored({"objects": stack, "region": [0, 0, 20, 20]}, [document], ["cell"])["scores"]["s1"]
    assert result["overlap"] is None and result["no_overlap"] == "many" and result["rows"][-1]["paired"] == 8


@pytest.mark.parametrize("limit", ["SHAPES_MAX", "TOUCHING_MAX"])
def test_too_many_shapes_or_touching_pairs_stop_the_comparison(monkeypatch, limit):
    monkeypatch.setattr(overlap, limit, 5)
    boxes = [box(0, 0, 10, 10) for _ in range(3)]
    with pytest.raises(TooMany):
        pair_by_overlap(boxes, boxes, SHARE, False)


# ---- Found by an independent review ---------------------------------------------------------------------------


def test_long_thin_outlines_overlap_by_their_share_too():
    """A strip 200 wide and 4 high against one moved 2 down share a third; the grid is stretched in each
    direction on its own, so the strip is not a few cells high."""
    assert iou(outlined(0, 0, 200, 4), outlined(0, 2, 200, 6)) == pytest.approx(1 / 3, abs=0.02)
    assert iou(outlined(0, 0, 4, 5000), outlined(2, 0, 6, 5000)) == pytest.approx(1 / 3, abs=0.02)
    assert iou(outlined(0, 0, 1000, 1), outlined(0, 1, 1000, 2)) < 0.02  # they only touch
    assert pair_by_overlap([outlined(0, 0, 200, 4)], [outlined(0, 2, 200, 6)], SHARE, False)[0] == [False]


def test_outlines_on_one_line_enclose_nothing():
    flat = {"x": 5, "y": 0, "cls": "cell", "outline": [[0, 0], [5, 0], [10, 0]]}
    assert iou(flat, flat) == 0.0


@pytest.mark.parametrize("bad", [[0, 0, float("inf"), 10], [float("nan"), 0, 10, 10], [0, 0, 10], "wide"])
def test_a_models_box_that_is_not_four_finite_numbers_is_no_shape(bad):
    """A marks file never holds such a box, but a model's result is not cleaned of one."""
    odd = {"x": 5, "y": 5, "cls": "cell", "box": bad}
    assert not has_shape(odd) and iou(odd, box(0, 0, 10, 10)) == 0.0
    document = {"id": "s1", "marks": [box(0, 0, 10, 10)], "distance": 10.0, "labels": {}}
    result = scored({"objects": [odd], "region": [0, 0, 20, 20]}, [document], ["cell"])["scores"]["s1"]
    assert result["overlap"] is None and result["no_overlap"] == "shapes" and result["rows"][-1]["paired"] == 1


def test_a_region_of_none_is_the_whole_picture_with_every_mark():
    far = box(1e19, 1e19, 1e19 + 10, 1e19 + 10)
    document = {"id": "s1", "marks": [box(0, 0, 10, 10), far], "distance": 10.0, "labels": {}}
    result = scored({"objects": [box(0, 0, 10, 10)], "region": None}, [document], ["cell"])["scores"]["s1"]
    assert result["in_region"] == [0, 1] and result["rows"][-1]["marked"] == 2
