"""A number for a whole picture: its declaration, its reading, and one number across many pictures."""

from __future__ import annotations

import math

import numpy as np
import pytest

from inferra.labels import clean_label
from inferra.number_scores import table
from inferra.outputs import LABEL, NUMBER, Output, lenient_outputs, read_outputs
from inferra.picture_numbers import clean_number, clean_numbers


def test_a_number_declares_its_unit_and_its_range_and_needs_no_classes():
    raw = [{"name": "age", "kind": "number", "unit": "years", "low": 0, "high": 120}, {"name": "count", "kind": "number"}]
    known, skipped = read_outputs(raw, "the manifest")
    assert known == (Output("age", NUMBER, unit="years", low=0.0, high=120.0), Output("count", NUMBER)) and skipped == ()
    assert [output.to_json() for output in known] == [{**raw[0], "classes": []}, {**raw[1], "classes": []}]
    assert lenient_outputs([output.to_json() for output in known]) == known


@pytest.mark.parametrize("change, said", [({"unit": 5}, "unit"), ({"unit": "u" * 41}, "unit"), ({"low": "a"}, "low"),
                                          ({"low": 5, "high": 5}, "below"), ({"high": float("inf")}, "high"),
                                          ({"low": True}, "low")])
def test_a_malformed_number_output_is_refused(change, said):
    with pytest.raises(ValueError, match=said):
        read_outputs([{"name": "age", "kind": "number", **change}], "the manifest")


def test_a_label_can_say_that_its_classes_are_in_order():
    raw = {"name": "grade", "kind": "label", "classes": ["1", "2", "3"], "ordered": True}
    (grade,), _ = read_outputs([raw], "the manifest")
    assert grade == Output("grade", LABEL, ("1", "2", "3"), ordered=True) and grade.to_json() == raw
    with pytest.raises(ValueError, match="ordered"):
        read_outputs([{**raw, "ordered": "yes"}], "the manifest")


@pytest.mark.parametrize("raw, read", [
    (7, {"value": 7.0}), (np.float32(0.5), {"value": 0.5}), (np.int64(3), {"value": 3.0}),
    ({"value": 41.5, "low": 39, "high": 44}, {"value": 41.5, "low": 39.0, "high": 44.0}),
    ({"value": 41.5, "low": 39}, {"value": 41.5, "low": 39.0}),
    ({"value": 1, "low": 4, "high": 2}, {"value": 1.0}),  # a range that runs backwards says nothing
    ({"value": 1, "low": "x"}, {"value": 1.0}),
    ("7", None), (True, None), (None, None), (math.nan, None), ({"low": 1}, None), (10 ** 400, None), ([1], None),
])
def test_a_number_is_read_with_its_range_or_not_at_all(raw, read):
    assert clean_number(raw) == read


def test_the_numbers_of_a_picture_are_read_by_name_and_the_unread_are_counted():
    assert clean_numbers({"age": 41, "width": "wide", "": 3}) == ({"age": {"value": 41.0}}, 2)
    assert clean_numbers(None) == ({}, 0) and clean_numbers([1]) == ({}, 1)
    assert clean_numbers({str(n): n for n in range(20)})[1] == 4  # at most 16 outputs


def test_a_confidence_given_as_a_numpy_number_is_kept():
    assert clean_label({"cls": "cat", "score": np.float32(0.5)}) == {"cls": "cat", "score": 0.5}


def picture(n: int, reference, answer) -> dict:
    """One picture of the table."""
    return {"media": f"m{n}", "name": f"p{n}.png", "reference": reference, "answer": answer}


def test_the_table_gives_the_errors_and_the_limits_that_hold_most_differences():
    found = table([picture(1, 10.0, 12.0), picture(2, 20.0, 19.0), picture(3, 30.0, 32.0), picture(4, None, 5.0),
                   picture(5, 7.0, None)])
    assert (found["pictures"], found["with_reference"], found["with_answer"], found["compared"]) == (5, 4, 4, 3)
    assert found["mean_error"] == pytest.approx(5 / 3) and found["bias"] == pytest.approx(1.0)
    spread = math.sqrt(3)  # the differences are 2, -1 and 2, whose sample standard deviation is the root of 3
    assert found["limits"] == pytest.approx([1 - 1.959964 * spread, 1 + 1.959964 * spread])
    assert found["largest"] == 2.0
    assert [row["name"] for row in found["rows"]] == ["p1.png", "p3.png", "p2.png", "p4.png", "p5.png"]
    assert [row["difference"] for row in found["rows"]] == [2.0, 2.0, -1.0, None, None]


def test_one_compared_picture_has_no_limits_and_none_has_no_numbers():
    one = table([picture(1, 1.0, 3.0)])
    assert (one["mean_error"], one["bias"], one["limits"]) == (2.0, 2.0, None)
    none = table([picture(1, None, 3.0)])
    assert (none["compared"], none["mean_error"], none["bias"], none["limits"], none["largest"]) == (0, None, None, None, None)


def test_differences_too_large_for_a_number_do_not_break_the_table():
    found = table([picture(1, -1.7e308, 1.7e308), picture(2, 1.0, 2.0)])
    assert found["compared"] == 1 and found["rows"][-1]["difference"] is None


def test_the_limits_are_left_out_when_they_are_no_numbers():
    assert table([picture(1, 0.0, 1e308), picture(2, 0.0, -1e308)])["limits"] is None


def test_what_only_rounding_left_is_no_difference():
    assert table([picture(1, 0.3, 0.1 + 0.2)])["rows"][0]["difference"] == 0
    assert table([picture(1, 41.0, 41.3), picture(2, 42.0, 41.9), picture(3, 43.0, 42.8)])["bias"] == 0
    assert table([picture(1, 1e-9, 2e-9)])["bias"] == pytest.approx(1e-9)  # small values keep their differences


def test_an_ordered_label_tells_how_far_the_answers_are_off():
    from inferra.label_scores import table as label_table

    def graded(reference: str, answer: str, n: int) -> dict:
        return {"media": str(n), "name": f"{n}.png", "reference": reference, "answer": answer, "score": None}

    pairs = [("1", "1"), ("1", "2"), ("2", "2"), ("3", "1"), ("3", "3")]
    rows = [graded(*pair, n) for n, pair in enumerate(pairs)]
    found = label_table(rows, ("1", "2", "3"), ordered=True)["ordered"]
    # Squared steps: observed 0+1+0+4+0 = 5; expected over the margins (2,1,2) and (2,2,1): 28 / 5... worked by hand
    expected = sum(r * a * (i - j) ** 2 for i, r in enumerate((2, 1, 2)) for j, a in enumerate((2, 2, 1))) / 5
    assert found["kappa"] == pytest.approx(1 - 5 / expected)
    assert (found["one_off"], found["further"]) == (1, 1) and found["within_one"] == pytest.approx(4 / 5)
    assert label_table(rows, ("1", "2", "3")).get("ordered") is None  # an unordered label has no steps
    assert label_table(rows, ("1", "2"), ordered=True).get("ordered") is None  # a class outside the order has no place in it
    same = label_table([graded("1", "1", 0)], ("1", "2"), ordered=True)["ordered"]
    assert same["kappa"] is None and same["within_one"] == 1.0  # one class on both sides: agreement by chance is certain
