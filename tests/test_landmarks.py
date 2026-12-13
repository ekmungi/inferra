"""Landmarks: their declaration and reading, how far a model's lie from the reference's, and what the server gives the
page for stored answers and for a Python model that gives some."""

from __future__ import annotations

import json
import math

import pytest

from conftest import small_picture, write_model
from handover_kit import change_manifest, make_kind_handover
from inferra.landmark_scores import distances, table
from inferra.landmarks import clean_landmarks, run_landmarks
from inferra.model_check import run as check
from inferra.outputs import read_outputs
from inferra.plugins import read_spec
from test_label_api import media_by_name, served

HAND = {"name": "hand", "kind": "landmarks", "points": ["wrist", "thumb", "index"], "lines": [["wrist", "thumb"]], "within": 2}
SHOWN = {**HAND, "classes": [], "within": 2.0}
TRUTH = [{"landmarks": {"hand": {"wrist": [4, 4], "thumb": [10, 4], "index": [16, 4]}}},
         {"landmarks": {"hand": {"wrist": [4, 4], "thumb": [10, 4], "index": None}}}, {}]
ANSWERS = [{"landmarks": {"hand": {"wrist": [4, 5], "thumb": [10, 8], "index": None}}},
           {"landmarks": {"hand": {"wrist": [4, 4], "thumb": [13, 8], "index": [1, 1]}}},
           {"landmarks": {"hand": {"wrist": [4, 4]}}}]
CARD = {"format": 2, "name": "Hands", "adapter": "detector.py:Detector", "classes": [], "outputs": [HAND]}
CODE = '''
class Detector:
    def load(self, folder, device, options):
        self.options = options

    def detect(self, image):
        places = {"wrist": [image.shape[1] / 2, 1.0], "thumb": None}
        if self.options.get("more"):
            places.update(elbow=[1, 1], index="here")
        return {"landmarks": {"hand": places}}
'''


def test_an_output_declares_its_points_and_how_they_are_joined():
    (found,), skipped = read_outputs([HAND], "a card")
    assert found.to_json() == SHOWN and skipped == ()


@pytest.mark.parametrize("wrong, word", [({"points": []}, "points"), ({"points": None}, "points"), ({"points": ["a", "a"]}, "twice"),
                                         ({"lines": [["wrist"]]}, "lines"), ({"lines": [["wrist", "elbow"]]}, "lines"),
                                         ({"lines": [["wrist", ["thumb"]]]}, "lines"), ({"within": 0}, "within"),
                                         ({"within": "near"}, "within")])
def test_a_declaration_that_cannot_be_used_is_refused(wrong, word):
    with pytest.raises(ValueError, match=word):
        read_outputs([{**HAND, **wrong}], "a card")


def test_places_are_read_and_a_point_without_one_is_left_out():
    raw = {"hand": {"wrist": [1, 2], "thumb": {"x": 3, "y": 4.5}, "index": None, "elbow": [1], "knee": [math.nan, 1], "toe": "x"},
           "foot": [1, 2]}
    found, unread = clean_landmarks(raw)
    assert found == {"hand": {"wrist": [1.0, 2.0], "thumb": [3.0, 4.5]}} and unread == 4
    assert clean_landmarks(None) == ({}, 0) and clean_landmarks([1]) == ({}, 1)


def test_distances_are_of_the_points_the_reference_marks():
    assert distances({"a": [0, 0], "b": [1, 1]}, {"a": [3, 4], "c": [0, 0]}, ["a", "b", "c"]) == {"a": 5.0, "b": None}


def test_the_table_counts_a_point_not_found_beside_the_distances():
    pictures = [{"media": str(n), "name": f"{n}.png", "reference": r, "answer": a} for n, (r, a) in enumerate([
        ({"a": [0, 0], "b": [0, 0]}, {"a": [3, 4]}), ({"a": [0, 0]}, {"a": [0, 1]}), (None, {"a": [0, 1]}), ({"a": [0, 0]}, None),
        ({"a": [0, 0]}, {})])]
    found = table(pictures, ["a", "b"], 2)
    assert [found[key] for key in ("marked", "compared", "missed", "mean", "largest", "share")] == [4, 2, 2, 3.0, 5.0, 0.25]
    assert [found[key] for key in ("pictures", "with_reference", "with_answer", "with_both")] == [5, 4, 4, 3]
    assert [(row["name"], row["mean"], row["missed"], row["worst"]) for row in found["rows"]] == [
        ("0.png", 5.0, 1, "a"), ("1.png", 1.0, 0, "a"), ("4.png", None, 1, None)]
    assert found["by_point"][1]["missed"] == 1 and found["by_point"][1]["mean"] is None
    empty = table([], ["a"], None)
    assert (empty["mean"], empty["largest"], empty["share"], empty["marked"]) == (None, None, None, 0)


@pytest.fixture
def hands(tmp_path):
    """Three pictures with landmarks, the last without a reference, two models, and the client of a server."""
    handover = make_kind_handover(tmp_path, [HAND], TRUTH, ANSWERS)
    write_model(tmp_path / "models" / "hands", CARD, CODE)
    write_model(tmp_path / "models" / "hands-more", {**CARD, "options": {"more": True}}, CODE)
    return served(tmp_path, handover)


def test_stored_landmarks_are_listed_with_their_picture(hands):
    client, project = hands
    media = media_by_name(client, project)
    first = client.get(f"/api/media/{media['pet-01.png']}").json()
    assert first["sets"][0]["landmarks"] == {"hand": {"wrist": [4.0, 4.0], "thumb": [10.0, 4.0], "index": [16.0, 4.0]}}
    assert first["answers"][0]["landmarks"] == {"hand": {"wrist": [4.0, 5.0], "thumb": [10.0, 8.0]}}
    assert first["answers"][0]["outputs"] == [SHOWN]


def test_the_landmarks_of_a_project_are_compared_across_its_pictures(hands):
    client, project = hands
    url, answers = f"/api/projects/{project['id']}/landmark-table", project["answers"][0]["id"]
    found = client.get(url, params={"answers": answers}).json()
    assert [found[key] for key in ("marked", "compared", "missed", "mean", "largest")] == [5, 4, 1, 2.5, 5.0]
    assert (found["share"], found["within"], found["output"], "mpp" in found) == (0.4, 2.0, "hand", False)
    assert [row["name"] for row in found["rows"]] == ["pet-01.png", "pet-02.png"]
    assert client.get(url, params={"answers": "none"}).status_code == 404
    assert client.get(url, params={"answers": answers, "output": "foot"}).status_code == 404


def test_the_references_declaration_holds_and_the_models_fills_what_it_leaves_out(tmp_path):
    def differ(manifest):
        reference = {key: value for key, value in HAND.items() if key != "lines"}
        manifest["ground_truth"]["outputs"] = [reference]
        manifest["models"][0]["answers"]["outputs"] = [{**HAND, "points": ["elbow", "wrist"], "lines": [["elbow", "wrist"]], "within": 10}]

    handover = make_kind_handover(tmp_path, [HAND], TRUTH, ANSWERS)
    change_manifest(handover, differ)
    client, project = served(tmp_path, handover)
    found = client.get(f"/api/projects/{project['id']}/landmark-table", params={"answers": project["answers"][0]["id"]}).json()
    assert [found[key] for key in ("marked", "missed", "within")] == [5, 1, 2.0]
    assert [point["name"] for point in found["by_point"]] == ["wrist", "thumb", "index", "elbow"]


def test_a_place_far_beyond_any_picture_is_not_read():
    assert clean_landmarks({"hand": {"wrist": [1e300, 1], "thumb": [5, -1e8], "index": [1, 2]}}) == ({"hand": {"index": [1.0, 2.0]}}, 2)


def test_a_model_gives_landmarks_in_picture_pixels(hands):
    client, project = hands
    body = {"media": media_by_name(client, project)["pet-01.png"], "model": "hands", "x": 0, "y": 0, "w": 20, "h": 10}
    found = client.post("/api/detect", json=body).json()
    assert found["landmarks"] == {"hand": {"wrist": [10.0, 1.0]}} and found["warnings"] == []
    more = client.post("/api/detect", json={**body, "model": "hands-more"}).json()
    assert more["landmarks"] == found["landmarks"] and "2 landmarks from the model were dropped" in more["warnings"][0]


def test_a_place_is_scaled_from_the_image_the_model_was_shown(tmp_path):
    spec = read_spec("hands", write_model(tmp_path / "hands", CARD, CODE))
    assert run_landmarks({"hand": {"wrist": [5, 5]}}, spec, (100, 50, 140, 70), (20, 10)) == ({"hand": {"wrist": [110.0, 60.0]}}, 0)
    assert run_landmarks({"foot": {"wrist": [5, 5]}}, spec, (0, 0, 1, 1), (1, 1)) == ({}, 1)


def test_the_model_check_writes_the_landmarks(tmp_path):
    folder, pictures, out = write_model(tmp_path / "hands", CARD, CODE), tmp_path / "pictures", tmp_path / "out.json"
    small_picture(pictures / "a.png")
    assert check([str(folder), "--pictures", str(pictures), "--out", str(out), "--device", "cpu"]) == (0, "")
    assert json.loads(out.read_text(encoding="utf-8"))["pictures"][0]["landmarks"] == {"hand": {"wrist": [10.0, 1.0]}}
