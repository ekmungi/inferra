"""Named outputs, the labels a marks file may carry, and how a model's label compares with the reference."""

from __future__ import annotations

import json
import math

import pytest

from inferra.label_scores import table, verdict, wilson
from inferra.labels import clean_labels
from inferra.outputs import LABEL, Output, lenient_outputs, read_outputs
from inferra.scoring import read_marks, read_marks_counted

# ---- Outputs ------------------------------------------------------------------------------------------------


def test_read_outputs_keeps_the_labels_and_names_what_it_skips():
    raw = [{"name": "digit", "kind": "label", "classes": ["0", "1"]},
           {"name": "tumour", "kind": "hologram", "classes": ["tumour"]}]
    known, skipped = read_outputs(raw, "the manifest's ground_truth")
    assert known == (Output("digit", LABEL, ("0", "1")),)
    assert skipped == ('"tumour" of the kind hologram',)


@pytest.mark.parametrize("raw, said", [
    ("digit", "must be a list"),
    ([{"kind": "label"}], "has no name"),
    ([{"name": "", "kind": "label", "classes": []}], "has no name"),
    ([{"name": "a", "kind": "label", "classes": ["x"]}, {"name": "a", "kind": "label", "classes": ["x"]}], "twice"),
    ([{"name": "a", "kind": "label"}], "classes"),
    ([{"name": "a", "kind": "label", "classes": ["x", "x"]}], "twice"),
    ([{"name": "a", "kind": "label", "classes": ["x", 3]}], "classes"),
    ([{"name": "a", "kind": 7, "classes": []}], "kind"),
    ([{"name": "n" * 81, "kind": "label", "classes": []}], "80"),
    ([{"name": f"o{n}", "kind": "label", "classes": []} for n in range(17)], "16"),
])
def test_read_outputs_refuses_a_malformed_list_with_the_reason(raw, said):
    with pytest.raises(ValueError, match=said):
        read_outputs(raw, "the manifest's ground_truth")


def test_lenient_outputs_drop_what_cannot_be_read():
    raw = [{"name": "digit", "kind": "label", "classes": ["0", "1"]}, {"name": "", "kind": "label"}, "x",
           {"name": "later", "kind": "hologram", "classes": []}]
    assert lenient_outputs(raw) == (Output("digit", LABEL, ("0", "1")),)
    assert lenient_outputs(None) == ()


def test_an_output_writes_itself_as_the_files_hold_it():
    assert Output("digit", LABEL, ("0", "1")).to_json() == {"name": "digit", "kind": "label", "classes": ["0", "1"]}


# ---- Labels in a file -----------------------------------------------------------------------------------------


def test_clean_labels_reads_a_class_a_score_and_the_other_scores():
    labels, unread = clean_labels({"digit": {"cls": "7", "score": 0.97, "scores": {"7": 0.97, "1": 0.02}},
                                   "parity": "odd"})
    assert labels == {"digit": {"cls": "7", "score": 0.97, "scores": {"7": 0.97, "1": 0.02}},
                      "parity": {"cls": "odd"}}
    assert unread == 0


def test_clean_labels_drops_and_counts_what_it_cannot_read():
    labels, unread = clean_labels({"a": {"cls": ""}, "b": 3, "": "x", "c": {"score": 0.5}, "d": {"cls": "ok"}})
    assert labels == {"d": {"cls": "ok"}}
    assert unread == 4


def test_clean_labels_leaves_out_a_score_that_is_no_confidence():
    labels, unread = clean_labels({"a": {"cls": "x", "score": "high", "scores": {"x": math.nan, "y": 0.2, "z": True}}})
    assert labels == {"a": {"cls": "x", "scores": {"y": 0.2}}}
    assert unread == 0
    assert clean_labels({"a": {"cls": "x", "score": 1.5}})[0] == {"a": {"cls": "x"}}


def test_clean_labels_cuts_names_and_reads_at_most_sixteen():
    labels, _ = clean_labels({"n" * 90: "c" * 90})
    assert labels == {"n" * 80: {"cls": "c" * 80}}
    many, unread = clean_labels({f"o{n}": "x" for n in range(20)})
    assert len(many) == 16 and unread == 4  # the labels beyond the sixteenth are counted, never dropped without a word


def test_no_labels_are_no_fault_but_anything_else_than_an_object_is_one():
    assert clean_labels(None) == ({}, 0)
    assert clean_labels(["digit"]) == ({}, 1)


def test_a_marks_file_gives_its_labels_and_a_file_without_them_gives_none(tmp_path):
    with_labels = tmp_path / "a.marks.json"
    with_labels.write_text(json.dumps({"picture": "a.png", "marks": [], "labels": {"digit": {"cls": "7"}, "x": 3}}))
    plain = tmp_path / "b.marks.json"
    plain.write_text(json.dumps({"picture": "b.png", "marks": [{"x": 1, "y": 2, "cls": "spot"}]}))
    document, unread = read_marks_counted(with_labels)
    assert document["labels"] == {"digit": {"cls": "7"}} and document["marks"] == []
    assert unread == 0  # the count is of boxes and outlines, as an import's warning words it; a bad label is logged
    assert read_marks(plain)["labels"] == {}


# ---- Scores ---------------------------------------------------------------------------------------------------


def test_a_verdict_needs_both_sides():
    assert verdict({"cls": "7"}, {"cls": "7", "score": 0.9}) is True
    assert verdict({"cls": "7"}, {"cls": "1"}) is False
    assert verdict(None, {"cls": "1"}) is None
    assert verdict({"cls": "7"}, None) is None


def test_the_wilson_interval_matches_a_value_computed_by_hand():
    low, high = wilson(202, 203)
    assert round(low, 3) == 0.973 and round(high, 3) == 0.999
    assert wilson(0, 0) is None


def _picture(n, reference, answer, score=None):
    return {"media": f"m{n}", "name": f"p{n}.png", "reference": reference, "answer": answer, "score": score}


def test_the_table_counts_right_and_wrong_answers_per_class():
    pictures = [_picture(1, "cat", "cat", 0.9), _picture(2, "cat", "dog", 0.8), _picture(3, "dog", "dog", 0.7),
                _picture(4, "dog", "dog", 0.6), _picture(5, None, "dog", 0.5), _picture(6, "cat", None)]
    found = table(pictures, ("dog", "cat", "bird"))
    assert (found["pictures"], found["with_reference"], found["with_answer"], found["compared"]) == (6, 5, 5, 4)
    assert found["correct"] == 3 and found["accuracy"] == 0.75
    assert found["classes"] == ["dog", "cat"]  # the declared order, without a class that does not occur
    assert found["counts"] == [[2, 0], [1, 1]]  # rows the reference, columns the answer
    by_class = {row["name"]: row for row in found["by_class"]}
    assert by_class["cat"] == {"name": "cat", "reference": 2, "answered": 1, "correct": 1, "recall": 0.5,
                               "precision": 1.0, "f1": 2 / 3}
    assert by_class["dog"]["recall"] == 1.0 and by_class["dog"]["precision"] == 2 / 3
    assert found["macro_f1"] == pytest.approx((2 / 3 + 0.8) / 2)
    assert found["interval"] == pytest.approx(list(wilson(3, 4)))


def test_the_table_lists_every_picture_with_its_verdict_and_the_most_confident_mistake_first():
    pictures = [_picture(1, "cat", "dog", 0.6), _picture(2, "cat", "dog", 0.95), _picture(3, "cat", "cat", 0.99),
                _picture(4, None, "dog", 0.5), _picture(5, "dog", "cat")]
    found = table(pictures, ())
    assert [(row["media"], row["correct"]) for row in found["rows"]] == [
        ("m2", False), ("m1", False), ("m5", False), ("m3", True), ("m4", None)]


def test_a_class_nobody_declared_comes_after_the_declared_ones_and_macro_f1_skips_a_class_without_reference():
    found = table([_picture(1, "b", "zebra"), _picture(2, "a", "a")], ("b", "a"))
    assert found["classes"] == ["b", "a", "zebra"]
    assert found["macro_f1"] == pytest.approx((0.0 + 1.0) / 2)  # zebra has no reference picture, so it is not averaged
    zebra = next(row for row in found["by_class"] if row["name"] == "zebra")
    assert zebra["recall"] is None and zebra["precision"] == 0.0


def test_an_empty_table_has_no_scores():
    found = table([_picture(1, None, "a"), _picture(2, "a", None)], ("a",))
    assert found["compared"] == 0 and found["accuracy"] is None and found["interval"] is None
    assert found["macro_f1"] is None and found["classes"] == [] and found["counts"] == []
