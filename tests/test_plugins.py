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
