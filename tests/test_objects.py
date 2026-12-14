"""The one object format: a centre and a class, with an optional score, box and outline; what a set's objects are
called as a whole; and marks files that keep their shapes."""

import json

import pytest
from PIL import Image

from inferra.annotation_formats.common import with_shapes
from inferra.annotations import read_annotations, write_marks
from inferra.objects import BOXES, MIXED, OUTLINES, POINTS, clean_object, merge_shapes, shape_of
from inferra.project_file import SHAPES
from inferra.scoring import read_marks, read_marks_counted

SQUARE = [[0, 0], [10, 0], [10, 10], [0, 10]]


def marks_file(path, marks, **fields):
    """A marks file holding the given entries."""
    path.write_text(json.dumps({"note": "by hand", "distance": 8, "marks": marks, **fields}), encoding="utf-8")
    return path


# One object

def test_an_object_keeps_its_score_box_and_outline():
    raw = {"x": 5, "y": 5, "cls": "a", "score": 0.9, "box": [0, 0, 10, 10], "outline": SQUARE, "id": 7}
    obj, dropped = clean_object(raw)
    assert obj == {"x": 5.0, "y": 5.0, "cls": "a", "score": 0.9, "box": [0, 0, 10, 10], "outline": SQUARE}
    assert dropped == 0 and raw["id"] == 7 and "id" not in obj


def test_a_malformed_box_or_outline_leaves_a_point_and_is_counted():
    obj, dropped = clean_object({"x": 5, "y": 5, "cls": "a", "box": [1, 2], "outline": [[0, 0], [1, 1]]})
    assert obj == {"x": 5.0, "y": 5.0, "cls": "a"} and dropped == 2


def test_a_box_written_as_corner_width_and_height_is_dropped_because_it_misses_the_centre():
    obj, dropped = clean_object({"x": 110, "y": 110, "cls": "a", "box": [100, 100, 20, 20]})  # x, y, w, h
    assert obj == {"x": 110.0, "y": 110.0, "cls": "a"} and dropped == 1


def test_a_centre_just_outside_its_box_keeps_the_box():
    obj, dropped = clean_object({"x": 10.5, "y": 5, "box": [0, 0, 10, 10]})  # rounding at the edge
    assert obj["box"] == [0, 0, 10, 10] and dropped == 0


def test_an_outline_away_from_its_centre_is_kept():
    # an object in several pieces keeps the outline of its largest piece, which need not surround the centre
    obj, dropped = clean_object({"x": 100, "y": 100, "outline": SQUARE})
    assert obj["outline"] == SQUARE and dropped == 0


def test_a_box_with_swapped_corners_is_put_right():
    obj, _ = clean_object({"x": 5, "y": 5, "box": [10, 10, 0, 0]})
    assert obj["box"] == [0, 0, 10, 10]


def test_shapes_written_as_nothing_are_not_counted():
    assert clean_object({"x": 1, "y": 2, "box": None, "outline": []}) == ({"x": 1.0, "y": 2.0, "cls": "object"}, 0)


@pytest.mark.parametrize("raw", [{}, {"x": 1}, {"y": 1}, {"x": "a", "y": 1}, {"x": None, "y": 1},
                                 {"x": float("nan"), "y": 1}, {"x": float("inf"), "y": 1}, {"x": 10 ** 400, "y": 1},
                                 "x", [1, 2], None])
def test_an_object_without_a_centre_is_dropped(raw):
    assert clean_object(raw) == (None, 0)


def test_the_centre_and_class_are_read_as_before():
    # numbers written as text, and true for 1, were always read as a centre; a class is cut to 80 characters
    obj, _ = clean_object({"x": "1.5", "y": True, "cls": "c" * 100})
    assert obj == {"x": 1.5, "y": 1.0, "cls": "c" * 80}
    assert clean_object({"x": 1, "y": 2})[0]["cls"] == "object"
    assert clean_object({"x": 1, "y": 2}, default_cls="plaque")[0]["cls"] == "plaque"
    assert clean_object({"x": 1, "y": 2, "cls": 3})[0]["cls"] == "3"


@pytest.mark.parametrize("score", ["high", float("nan"), float("inf"), True, None, [0.5]])
def test_a_score_that_is_not_a_number_is_left_out_without_counting(score):
    assert clean_object({"x": 1, "y": 2, "score": score}) == ({"x": 1.0, "y": 2.0, "cls": "object"}, 0)


def test_an_object_given_shapes_is_a_new_object():
    point = {"x": 5.0, "y": 5.0, "cls": "a"}
    shaped, dropped = with_shapes(point, box=[0, 0, 10, 10], outline=[[0, 0], [1, "a"], [2, 2]])
    assert shaped == {**point, "box": [0, 0, 10, 10]} and dropped == 1
    assert point == {"x": 5.0, "y": 5.0, "cls": "a"}
    assert with_shapes(point) == (point, 0)


# A set's shape

def test_a_set_is_points_boxes_outlines_or_mixed():
    point, boxed = {"x": 1, "y": 1}, {"x": 1, "y": 1, "box": [0, 0, 2, 2]}
    outlined = {"x": 5, "y": 5, "box": [0, 0, 10, 10], "outline": SQUARE}  # an outline counts even with a box
    assert shape_of([point, point]) == POINTS == "points"
    assert shape_of([boxed]) == BOXES == "boxes"
    assert shape_of([outlined, {"x": 1, "y": 1, "outline": SQUARE}]) == OUTLINES == "outlines"
    assert shape_of([point, outlined]) == MIXED == "mixed"
    assert shape_of([]) == POINTS
    assert {POINTS, BOXES, OUTLINES, MIXED} == set(SHAPES)


def test_two_shapes_merge_into_mixed_unless_they_agree():
    assert merge_shapes(POINTS, POINTS) == POINTS
    assert merge_shapes(OUTLINES, POINTS) == MIXED
    assert merge_shapes(MIXED, OUTLINES) == MIXED
    assert merge_shapes("triangles", BOXES) == BOXES  # a name that is not a shape is passed over
    assert merge_shapes(OUTLINES, "") == OUTLINES


# Marks files

def test_a_marks_file_keeps_its_shapes_and_counts_the_malformed_ones(tmp_path):
    path = marks_file(tmp_path / "a.marks.json", [
        {"x": 5, "y": 5, "cls": "a", "box": [0, 0, 10, 10], "outline": SQUARE},
        {"x": 50, "y": 50, "cls": "a", "box": "wide", "outline": [[0, 0], [1, 1]]},
        {"x": "no", "y": 1, "box": [0, 0, 2, 2]},  # no centre: dropped as before, its box not counted
    ])
    document, dropped = read_marks_counted(path)
    assert document == {"note": "by hand", "distance": 8.0, "marks": [
        {"x": 5.0, "y": 5.0, "cls": "a", "box": [0, 0, 10, 10], "outline": SQUARE},
        {"x": 50.0, "y": 50.0, "cls": "a"}], "labels": {}, "areas": {}, "numbers": {}, "heat": {}, "landmarks": {}}
    assert dropped == 2 and read_marks(path) == document
    path.write_text("[1, 2]")
    assert read_marks_counted(path) == (None, 0)


def test_written_shapes_read_back_unchanged(tmp_path):
    document = {"note": "imported", "distance": 6.0, "marks": [
        {"x": 5.0, "y": 5.0, "cls": "a", "score": 0.5, "box": [0, 0, 10, 10], "outline": SQUARE},
        {"x": 1.5, "y": 2.0, "cls": "b"}]}
    write_marks(document, tmp_path / "a.marks.json")
    assert read_marks(tmp_path / "a.marks.json") == {**document, "labels": {}, "areas": {}, "numbers": {}, "heat": {}, "landmarks": {}}


def test_importing_a_marks_file_warns_about_shapes_it_could_not_read(tmp_path):
    Image.new("RGB", (60, 40)).save(tmp_path / "a.png")
    path = marks_file(tmp_path / "a.marks.json", [
        {"x": 5, "y": 5, "cls": "a", "outline": SQUARE},
        {"x": 20, "y": 20, "cls": "a", "outline": [[0, 0], ["x", 1], [2, 2]]},
        {"x": 30, "y": 30, "cls": "a", "box": [1, 2, 3]}])
    imported = read_annotations(path, {"a.png": tmp_path / "a.png"})
    assert imported.marked["a.png"]["marks"] == [{"x": 5.0, "y": 5.0, "cls": "a", "outline": SQUARE},
                                                 {"x": 20.0, "y": 20.0, "cls": "a"},
                                                 {"x": 30.0, "y": 30.0, "cls": "a"}]
    assert ("a.marks.json: 2 boxes or outlines could not be read, so their objects are kept without them"
            in imported.warnings)


def test_one_shape_that_could_not_be_read_is_named_in_the_singular(tmp_path):
    Image.new("RGB", (60, 40)).save(tmp_path / "a.png")
    path = marks_file(tmp_path / "a.marks.json", [{"x": 5, "y": 5, "box": [1, 2, 3]}])
    imported = read_annotations(path, {"a.png": tmp_path / "a.png"})
    assert ("a.marks.json: 1 box or outline could not be read, so its object is kept without it"
            in imported.warnings)
