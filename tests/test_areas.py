"""Areas: a class for each pixel, read from a picture file of class numbers, sampled and compared."""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from inferra import areas
from inferra.areas import Areas, clean_areas, compare, describe, grid_shape, load_map, sample, shown_png
from inferra.outputs import AREAS, Output, read_outputs
from inferra.scoring import read_marks


def write_map(path, array):
    """Write a map of class numbers as an 8-bit grey PNG and return the path."""
    Image.fromarray(np.asarray(array, dtype=np.uint8), "L").save(path)
    return path


def test_an_output_of_the_kind_areas_is_one_inferra_shows():
    known, skipped = read_outputs([{"name": "tissue", "kind": "areas", "classes": ["tumour", "stroma"]}], "a card")
    assert known == (Output("tissue", AREAS, ("tumour", "stroma")),) and skipped == ()
    with pytest.raises(ValueError, match="at most 255"):
        read_outputs([{"name": "t", "kind": "areas", "classes": [f"c{n}" for n in range(256)]}], "a card")


def test_a_marks_file_names_its_areas_files(tmp_path):
    read, unread = clean_areas({"tissue": {"file": "a.tissue.areas.png", "scale": 4}, "plain": {"file": "b.png"},
                                "bad": {"file": "../x.png"}, "worse": {"file": "x.gif"}, "odd": 3,
                                "zero": {"file": "c.png", "scale": 0}})
    assert read == {"tissue": {"file": "a.tissue.areas.png", "scale": 4.0}, "plain": {"file": "b.png", "scale": 1.0}}
    assert unread == 4 and clean_areas(None) == ({}, 0)
    path = tmp_path / "a.marks.json"
    path.write_text('{"picture": "a.png", "marks": [], "areas": {"tissue": {"file": "a.tissue.png", "scale": 2}}}')
    assert read_marks(path)["areas"] == {"tissue": {"file": "a.tissue.png", "scale": 2.0}}
    path.write_text('{"picture": "a.png", "marks": []}')
    assert read_marks(path)["areas"] == {}


def test_a_map_is_read_as_class_numbers_and_anything_else_is_refused(tmp_path):
    grey = write_map(tmp_path / "grey.png", [[0, 1], [2, 2]])
    assert load_map(grey).tolist() == [[0, 1], [2, 2]] and describe(grey, 4.0) == {"scale": 4.0, "extent": [8.0, 8.0]}
    Image.new("RGB", (2, 2), "red").save(tmp_path / "colour.png")
    with pytest.raises(ValueError, match="8-bit grey"):
        load_map(tmp_path / "colour.png")
    (tmp_path / "broken.png").write_bytes(b"not a picture")
    with pytest.raises(ValueError, match="cannot be read"):
        load_map(tmp_path / "broken.png")
    assert describe(tmp_path / "broken.png", 1.0) is None and describe(tmp_path / "none.png", 1.0) is None


def test_a_map_too_large_is_refused_before_it_is_decoded(tmp_path, monkeypatch):
    monkeypatch.setattr(areas, "SIDE_MAX", 8)
    write_map(tmp_path / "big.png", np.zeros((4, 9)))
    with pytest.raises(ValueError, match="larger than"):
        load_map(tmp_path / "big.png")


def test_a_changed_file_is_read_again(tmp_path):
    path = write_map(tmp_path / "m.png", [[1]])
    assert load_map(path).tolist() == [[1]]
    write_map(path, [[2, 2]])
    assert load_map(path).tolist() == [[2, 2]]


def test_sampling_takes_the_class_under_each_point_of_a_grid_and_none_outside_the_map():
    found = Areas(np.array([[1, 2], [3, 4]], dtype=np.uint8), (0.0, 0.0, 8.0, 8.0), ("a", "b", "c", "d"))
    assert sample(found, (0, 0, 8, 8), (2, 2)).tolist() == [[1, 2], [3, 4]]
    assert sample(found, (0, 0, 8, 8), (4, 4))[0].tolist() == [1, 1, 2, 2]
    assert sample(found, (4, 4, 12, 12), (2, 2)).tolist() == [[4, 0], [0, 0]]  # beyond the map there is no class
    assert grid_shape((0, 0, 100, 50), 4.0) == (13, 25) and grid_shape((0, 0, 1e6, 1e6), 1.0) == (2048, 2048)


def test_two_maps_are_compared_class_by_class_by_name():
    reference = np.array([[1, 1, 2, 2], [1, 1, 2, 2]], dtype=np.uint8)  # 1 tumour, 2 stroma
    answer = np.array([[2, 2, 2, 1], [2, 0, 1, 1]], dtype=np.uint8)  # numbered the other way: 1 stroma, 2 tumour
    found = compare(reference, ("tumour", "stroma"), answer, ("stroma", "tumour", "fat"))
    rows = {row["name"]: row for row in found["rows"]}
    assert list(rows) == ["tumour", "stroma"]  # fat occurs on neither side, so it has no row
    assert rows["tumour"] == {"name": "tumour", "reference": 0.5, "answer": 0.5, "dice": 0.75, "iou": 0.6}
    assert rows["stroma"]["dice"] == pytest.approx(2 * 3 / 7) and rows["stroma"]["iou"] == pytest.approx(3 / 4)
    assert found["mean_dice"] == pytest.approx((0.75 + 6 / 7) / 2)


def test_a_class_on_one_side_only_scores_zero_and_no_class_at_all_gives_no_mean():
    reference, answer = np.array([[1, 0]], dtype=np.uint8), np.array([[0, 2]], dtype=np.uint8)
    rows = compare(reference, ("a", "b"), answer, ("a", "b"))["rows"]
    assert [(row["name"], row["dice"], row["iou"]) for row in rows] == [("a", 0.0, 0.0), ("b", 0.0, 0.0)]
    empty = compare(np.zeros((2, 2), np.uint8), ("a",), np.zeros((2, 2), np.uint8), ("a",))
    assert empty == {"rows": [], "mean_dice": None}
    high = compare(np.array([[9]], np.uint8), ("a",), np.array([[1]], np.uint8), ("a",))  # 9 names no class
    assert high["rows"] == [{"name": "a", "reference": 0.0, "answer": 1.0, "dice": 0.0, "iou": 0.0}]


def test_the_picture_sent_to_the_page_is_an_8_bit_grey_png_of_limited_size():
    import io
    wide = np.tile(np.arange(10, dtype=np.uint8), (2, 500))  # 2 by 5000
    sent = Image.open(io.BytesIO(shown_png(wide, side=1000)))
    assert sent.mode == "L" and sent.size == (1000, 1) and sent.info == {}
    small = Image.open(io.BytesIO(shown_png(np.array([[0, 3]], np.uint8))))
    assert np.array(small).tolist() == [[0, 3]]
