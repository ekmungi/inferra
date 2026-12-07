"""Reading JSON that another tool may have written or that was damaged: odd text, deep nesting and odd numbers."""

import json

import pytest

from inferra.json_files import parse_json, positive_number, read_json

CONTENT = {"a\ud800": ["b\udfff", "Zählung \U0001f9eb", 0.5, None, True], "c": "null \x00", "d": "\\ud800"}


def test_a_file_is_read_whatever_text_it_holds(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps(CONTENT), encoding="utf-8")
    assert read_json(tmp_path / "a.json") == CONTENT


def test_half_characters_are_replaced_in_values_and_names_where_asked(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps(CONTENT), encoding="utf-8")
    assert read_json(tmp_path / "a.json", whole_text=True) == {
        "a?": ["b?", "Zählung \U0001f9eb", 0.5, None, True], "c": "null \x00", "d": "\\ud800"}


def test_very_deep_nesting_is_refused_like_any_damaged_file(tmp_path):
    deep = "[" * 100_000 + "]" * 100_000
    with pytest.raises(ValueError, match="nested too deeply"):
        parse_json(deep)
    (tmp_path / "a.json").write_text(deep, encoding="utf-8")
    for whole_text in (False, True):
        with pytest.raises(ValueError, match="nested too deeply"):
            read_json(tmp_path / "a.json", whole_text=whole_text)
    with pytest.raises(OSError):
        read_json(tmp_path / "missing.json")


def test_a_positive_number_is_finite_and_not_text():
    assert positive_number(2) == 2.0 and positive_number(0.25) == 0.25
    for odd in (0, -1, float("inf"), float("nan"), 10**400, True, "2", None, [1]):
        assert positive_number(odd) is None
