"""The model contract: reading model.json, listing model folders and loading a detector."""

import numpy as np
import pytest

from conftest import write_model
from inferra.plugins import list_models, load_detector, read_spec

TWO_ARGUMENT_LOAD = """
class Detector:
    def load(self, folder, device):
        self.device = device

    def detect(self, image):
        return [{"x": 1.5, "y": 2.5, "cls": "thing"}]
"""

THREE_ARGUMENT_LOAD = """
class Detector:
    def load(self, folder, device, options):
        self.options = options

    def detect(self, image, cancel=None):
        return []
"""


def test_the_example_model_is_listed_last_and_can_run(tmp_path):
    write_model(tmp_path / "mine", {"adapter": "detector.py:Detector"}, TWO_ARGUMENT_LOAD)
    specs = list_models(tmp_path)
    assert [s.id for s in specs] == ["mine", "blob-finder"]
    example = specs[-1]
    assert example.example and example.available and example.classes == ("dark spot", "light spot")


def test_a_model_folder_is_read_with_defaults(tmp_path):
    folder = write_model(tmp_path / "Cars", {"adapter": "detector.py:Detector", "projects": ["Traffic"]}, TWO_ARGUMENT_LOAD)
    spec = read_spec("cars", folder)
    assert spec.name == "cars" and spec.classes == ("object",) and spec.target_classes == ("object",)
    assert spec.projects == ("traffic",) and spec.serves("TRAFFIC") and not spec.serves("wildlife")
    assert spec.mpp is None and spec.available


def test_only_valid_colours_are_kept(tmp_path):
    folder = write_model(tmp_path / "m", {"adapter": "detector.py:Detector", "classes": ["a", "b"],
                                          "colors": {"a": "#12ab9f", "b": "red"}}, TWO_ARGUMENT_LOAD)
    assert read_spec("m", folder).colors == {"a": "#12ab9f"}


@pytest.mark.parametrize("card, problem", [
    ({"adapter": "detector:Detector"}, "must name a class"),
    ({"adapter": "missing.py:Detector"}, "not in the model folder"),
    ({"adapter": "../detector.py:Detector"}, "inside the model folder"),
    ({"adapter": "detector.py:Detector", "mpp": -1}, "mpp"),
    ({"adapter": "detector.py:Detector", "options": [1]}, "options"),
])
def test_a_bad_model_json_is_listed_as_not_usable_with_the_reason(tmp_path, card, problem):
    write_model(tmp_path / "bad", card, TWO_ARGUMENT_LOAD)
    spec = next(s for s in list_models(tmp_path) if s.id == "bad")
    assert not spec.available and problem in spec.error


def test_a_model_whose_weights_are_missing_cannot_run(tmp_path):
    folder = write_model(tmp_path / "w", {"adapter": "detector.py:Detector", "weights": "model.pt"}, TWO_ARGUMENT_LOAD)
    spec = read_spec("w", folder)
    assert not spec.available and "model.pt" in spec.error
    with pytest.raises(RuntimeError):
        load_detector(spec, "cpu")
    (folder / "model.pt").write_bytes(b"weights")
    assert read_spec("w", folder).available


def test_folder_names_become_ids_and_clashes_get_a_suffix(tmp_path):
    write_model(tmp_path / "models" / "Finder", {"adapter": "detector.py:Detector"}, TWO_ARGUMENT_LOAD)
    added = write_model(tmp_path / "elsewhere" / "finder", {"adapter": "detector.py:Detector"}, TWO_ARGUMENT_LOAD)
    reserved = write_model(tmp_path / "more" / "marks", {"adapter": "detector.py:Detector"}, TWO_ARGUMENT_LOAD)
    ids = [s.id for s in list_models(tmp_path / "models", [added, reserved])]
    assert ids[0] == "finder" and ids[1].startswith("finder-") and len(ids[1]) == len("finder-") + 4
    assert "marks-model" in ids and "marks" not in ids  # "marks" is the page's choice for people's marks
    assert ids == [s.id for s in list_models(tmp_path / "models", [added, reserved])]  # the same between starts


def test_a_detector_loads_with_two_or_three_arguments(tmp_path):
    two = read_spec("two", write_model(tmp_path / "two", {"adapter": "detector.py:Detector"}, TWO_ARGUMENT_LOAD))
    three = read_spec("three", write_model(tmp_path / "three", {"adapter": "detector.py:Detector", "options": {"k": 3}},
                                           THREE_ARGUMENT_LOAD))
    assert load_detector(two, "cpu").detect(np.zeros((4, 4, 3), np.uint8))[0]["cls"] == "thing"
    assert load_detector(three, "cpu").options == {"k": 3}


def test_a_model_names_its_projects_and_the_old_field_still_works(tmp_path):
    new = write_model(tmp_path / "new", {"adapter": "detector.py:Detector", "projects": ["Traffic"]}, TWO_ARGUMENT_LOAD)
    old = write_model(tmp_path / "old", {"adapter": "detector.py:Detector", "use_cases": ["Traffic"]}, TWO_ARGUMENT_LOAD)
    assert read_spec("new", new).projects == ("traffic",) == read_spec("old", old).projects
    assert read_spec("new", new).public()["projects"] == ["traffic"]


def test_a_card_without_a_format_number_reads_as_format_1(tmp_path):
    folder = write_model(tmp_path / "m", {"adapter": "detector.py:Detector"}, TWO_ARGUMENT_LOAD)
    assert read_spec("m", folder).available


def test_a_card_of_format_1_is_read(tmp_path):
    folder = write_model(tmp_path / "m", {"format": 1, "adapter": "detector.py:Detector"}, TWO_ARGUMENT_LOAD)
    assert read_spec("m", folder).available


def test_a_card_from_a_newer_inferra_is_listed_with_both_numbers(tmp_path):
    write_model(tmp_path / "new", {"format": 2}, TWO_ARGUMENT_LOAD)  # no adapter: a later format may rename it
    spec = next(s for s in list_models(tmp_path) if s.id == "new")
    assert not spec.available
    assert "format 2" in spec.error and "format 1" in spec.error and "update Inferra" in spec.error


@pytest.mark.parametrize("value", [True, 0, -1, 1.5, "1", None])
def test_a_format_that_is_not_a_whole_number_of_1_or_more_is_refused(tmp_path, value):
    write_model(tmp_path / "odd", {"format": value, "adapter": "detector.py:Detector"}, TWO_ARGUMENT_LOAD)
    spec = next(s for s in list_models(tmp_path) if s.id == "odd")
    assert not spec.available and "format must be a whole number of 1 or more" in spec.error
