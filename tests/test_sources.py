"""The add buttons' storage: model folders that stay where they are, and the list Inferra 0.1 wrote."""

import json

from conftest import write_model
from inferra.sources import add_model, added_models, read_sources


def test_a_model_folder_is_added_only_when_its_model_json_is_valid(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    good = write_model(tmp_path / "good", {"adapter": "detector.py:Detector"}, "class Detector:\n    pass\n")
    bad = write_model(tmp_path / "bad", {"adapter": "nothing"}, "")
    empty = tmp_path / "empty"
    empty.mkdir()
    assert add_model(data, good).added == 1
    assert add_model(data, good).added == 0  # added before
    assert "not valid" in add_model(data, bad).refused[0]
    assert "no model.json" in add_model(data, empty).refused[0]
    assert added_models(data) == [good.resolve()]


def test_a_damaged_list_reads_as_empty(tmp_path):
    (tmp_path / ".sources.json").write_text(json.dumps({"media": [{"path": 3}]}))
    assert read_sources(tmp_path) == {"media": [], "models": []}


def test_a_list_written_by_inferra_0_1_still_reads(tmp_path):
    (tmp_path / ".sources.json").write_text(json.dumps({"media": [{"use_case": "traffic", "path": "C:/x.png"}], "models": []}))
    assert read_sources(tmp_path)["media"] == [{"project": "traffic", "path": "C:/x.png"}]
