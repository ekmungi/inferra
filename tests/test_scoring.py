"""Comparing what a model found with people's marks: one-to-one pairing and the scores per class."""

import json

from inferra.scoring import ALL, pair, read_marks, score


def mark(x, y, cls="a"):
    return {"x": x, "y": y, "cls": cls}


def test_each_mark_pairs_with_one_object_at_most_closest_first():
    marks = [mark(0, 0), mark(10, 0)]
    objects = [mark(1, 0), mark(2, 0)]  # both near the first mark; only one may take it
    mark_ok, object_ok = pair(marks, objects, distance=5, by_class=False)
    assert mark_ok == [True, False] and object_ok == [True, False]


def test_pairing_by_class_leaves_a_wrong_class_unpaired():
    assert pair([mark(0, 0, "a")], [mark(1, 1, "b")], 5, by_class=True) == ([False], [False])
    assert pair([mark(0, 0, "a")], [mark(1, 1, "b")], 5, by_class=False) == ([True], [True])


def test_an_object_beyond_the_distance_does_not_pair():
    assert pair([mark(0, 0)], [mark(6, 0)], 5, by_class=False) == ([False], [False])


def test_scores_come_per_class_when_the_model_knows_every_marked_class():
    marks = [mark(0, 0, "a"), mark(50, 0, "a"), mark(100, 0, "b")]
    objects = [mark(1, 0, "a"), mark(101, 0, "b"), mark(200, 0, "b")]
    result = score(marks, objects, model_classes=["a", "b"], distance=5)
    rows = {r["name"]: r for r in result["rows"]}
    assert result["by_class"] and set(rows) == {"a", "b", ALL}
    assert (rows["a"]["marked"], rows["a"]["found"], rows["a"]["paired"]) == (2, 1, 1)
    assert rows["a"]["precision"] == 1 and rows["a"]["recall"] == 0.5
    assert (rows[ALL]["marked"], rows[ALL]["found"], rows[ALL]["paired"]) == (3, 3, 2)


def test_scores_ignore_class_when_the_marks_use_a_class_the_model_lacks():
    result = score([mark(0, 0, "cell")], [mark(0, 0, "nucleus")], model_classes=["nucleus"], distance=5)
    assert not result["by_class"] and [r["name"] for r in result["rows"]] == [ALL]
    assert result["rows"][0]["paired"] == 1


def test_a_marks_file_drops_bad_entries_and_keeps_a_sane_distance(tmp_path):
    path = tmp_path / "a.marks.json"
    path.write_text(json.dumps({"note": "by hand", "distance": -3,
                                "marks": [{"x": 1, "y": 2, "cls": "a"}, {"x": "no"}, {"y": 4}, {"x": 5, "y": 6}]}))
    marks = read_marks(path)
    assert marks["note"] == "by hand" and marks["distance"] == 10
    assert marks["marks"] == [{"x": 1.0, "y": 2.0, "cls": "a"}, {"x": 5.0, "y": 6.0, "cls": "object"}]
    path.write_text("[1, 2]")
    assert read_marks(path) is None


def test_a_mark_whose_centre_is_not_a_finite_number_is_dropped(tmp_path):
    # such a mark used to be kept, and then pairing failed on it, so dropping it changes no score that worked
    path = tmp_path / "a.marks.json"
    path.write_text('{"marks": [{"x": NaN, "y": 1}, {"x": Infinity, "y": 2}, {"x": 3, "y": 4}]}')
    marks = read_marks(path)["marks"]
    assert marks == [{"x": 3.0, "y": 4.0, "cls": "object"}]
    assert score(marks, [mark(3, 4, "object")], ["object"], 5)["rows"][0]["paired"] == 1
