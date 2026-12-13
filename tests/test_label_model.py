"""A Python model that gives a label for the picture: its card's outputs, a run in the page and the model check."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from conftest import write_model
from handover_kit import make_label_handover
from inferra.model_check import run as check
from inferra.outputs import LABEL, Output
from inferra.plugins import MODEL_FORMAT, read_spec
from inferra.project_command import run as project_command
from inferra.scoring import scored
from inferra.server import create_app

CARD = {"format": 2, "name": "Brightness", "adapter": "detector.py:Detector", "classes": [],
        "outputs": [{"name": "animal", "kind": "label", "classes": ["dog", "cat"]}]}
# Calls a bright picture a cat and a dark one a dog, and can be told to answer in other ways
CODE = '''
class Detector:
    def load(self, folder, device, options):
        self.mode = options.get("mode", "label")

    def detect(self, image):
        bright = float(image.mean()) / 255
        cls = "cat" if bright > 0.5 else "dog"
        label = {"cls": cls, "score": max(bright, 1 - bright), "scores": {"cat": bright, "dog": 1 - bright}}
        if self.mode == "list":
            return [{"x": 1, "y": 1, "cls": "spot", "score": 1.0}]
        if self.mode == "undeclared":
            return {"objects": [], "labels": {"animal": {"cls": "bird"}, "colour": {"cls": "white"}}}
        if self.mode == "both":
            return {"objects": [{"x": 2, "y": 3, "cls": "spot", "score": 0.5}], "labels": {"animal": label}}
        return {"labels": {"animal": label}}
'''


def model(folder: Path, **card) -> Path:
    """A model folder with the brightness classifier and a card changed by card."""
    return write_model(folder, {**CARD, **card}, CODE)


def test_a_card_declares_its_outputs_and_a_card_without_them_has_none(tmp_path):
    spec = read_spec("brightness", model(tmp_path / "brightness"))
    assert MODEL_FORMAT == 2 and spec.available and spec.classes == ()
    assert spec.outputs == (Output("animal", LABEL, ("dog", "cat")),)
    assert spec.public()["outputs"] == CARD["outputs"]
    plain = read_spec("plain", write_model(tmp_path / "plain", {"adapter": "detector.py:Detector"}, CODE))
    assert plain.outputs == () and plain.public()["outputs"] == []


def test_an_output_of_a_later_kind_is_passed_over_and_a_malformed_list_makes_the_model_unusable(tmp_path):
    later = read_spec("later", model(tmp_path / "later", outputs=[*CARD["outputs"],
                                                                {"name": "tumour", "kind": "hologram", "classes": ["t"]}]))
    assert [output.name for output in later.outputs] == ["animal"]
    with pytest.raises(ValueError, match="outputs must be a list"):
        read_spec("bad", model(tmp_path / "bad", outputs="animal"))
    with pytest.raises(ValueError, match="this model card is format 3; this Inferra reads format 2"):
        read_spec("newer", model(tmp_path / "newer", format=3))


@pytest.fixture
def served(tmp_path):
    """A client on the pets project (reference cat, cat, dog, dog; white pictures), with the classifier offered."""
    handover, data = make_label_handover(tmp_path), tmp_path / "data"
    code, answer = project_command([str(handover), "--data", str(data)], clock=lambda: date(2026, 12, 13))
    assert code == 0, answer
    model(tmp_path / "models" / "brightness")
    model(tmp_path / "models" / "undeclared", options={"mode": "undeclared"})
    model(tmp_path / "models" / "both", options={"mode": "both"}, classes=["spot"])
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url="http://127.0.0.1:8800")
    media = {m["name"]: m["id"] for m in client.get("/api/media", params={"project": answer["project"]}).json()}
    reference = client.get(f"/api/media/{media['pet-01.png']}").json()["sets"][0]["id"]
    return client, media, reference


def detect(client, media_id, model_id, w=20, h=10):
    """Run a model on a region from the picture's top-left corner."""
    answer = client.post("/api/detect", json={"media": media_id, "model": model_id, "x": 0, "y": 0, "w": w, "h": h})
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_a_run_on_the_whole_picture_gives_the_label_and_its_verdict(served):
    client, media, reference = served
    found = detect(client, media["pet-01.png"], "brightness")
    assert found["objects"] == [] and found["whole"] is True and found["warnings"] == []
    assert found["labels"] == {"animal": {"cls": "cat", "score": 1.0, "scores": {"cat": 1.0, "dog": 0.0}}}
    assert found["scores"][reference]["labels"] == {"animal": {"reference": "cat", "correct": True}}
    wrong = detect(client, media["pet-03.png"], "brightness")
    assert wrong["scores"][reference]["labels"] == {"animal": {"reference": "dog", "correct": False}}


def test_a_run_on_a_part_of_the_picture_gets_no_verdict(served):
    client, media, reference = served
    found = detect(client, media["pet-01.png"], "brightness", w=10)
    assert found["whole"] is False and found["labels"]["animal"]["cls"] == "cat"
    assert found["scores"][reference]["labels"] == {}


def test_a_label_the_card_does_not_declare_is_dropped_with_a_warning(served):
    client, media, _ = served
    found = detect(client, media["pet-01.png"], "undeclared")
    assert found["labels"] == {}
    assert found["warnings"] == ["2 labels from the model were dropped, because the model's card does not declare "
                                 "their output or their class."]


def test_a_model_may_give_objects_and_a_label_together(served):
    client, media, reference = served
    found = detect(client, media["pet-01.png"], "both")
    assert [o["cls"] for o in found["objects"]] == ["spot"] and found["counts"] == {"spot": 1}
    assert found["labels"]["animal"]["cls"] == "cat" and found["scores"][reference]["rows"][-1]["found"] == 1


def test_a_model_without_outputs_answers_as_before(client):
    project = next(p["id"] for p in client.get("/api/projects").json() if p["name"] == "Demo")
    media = next(m for m in client.get("/api/media", params={"project": project}).json() if m["name"] == "images/spots.png")
    found = detect(client, media["id"], "blob-finder", w=50, h=50)
    assert "labels" not in found and "whole" not in found
    assert all("labels" not in score for score in found["scores"].values())


def test_scored_gives_no_label_verdict_without_a_reference_label():
    result = {"objects": [], "region": [0, 0, 20, 10], "labels": {"animal": {"cls": "cat"}}, "whole": True}
    document = {"id": "s1", "marks": [], "distance": 10.0, "labels": {}}
    assert scored(result, [document], ())["scores"]["s1"]["labels"] == {"animal": {"reference": None, "correct": None}}


def test_the_model_check_writes_labels_in_format_2_and_stays_format_1_without_outputs(tmp_path):
    pictures = tmp_path / "pictures"
    pictures.mkdir()
    Image.new("RGB", (30, 20), "white").save(pictures / "white.png")
    Image.new("RGB", (30, 20), "black").save(pictures / "black.png")
    out = tmp_path / "check.json"
    assert check([str(model(tmp_path / "brightness")), "--pictures", str(pictures), "--out", str(out),
                  "--device", "cpu"]) == (0, "")
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["format"] == 2 and written["model"]["outputs"] == CARD["outputs"]
    assert [(p["picture"], p["labels"]["animal"]["cls"], p["objects"]) for p in written["pictures"]] == [
        ("black.png", "dog", []), ("white.png", "cat", [])]
    plain = write_model(tmp_path / "plain", {"adapter": "detector.py:Detector", "options": {"mode": "list"}}, CODE)
    assert check([str(plain), "--pictures", str(pictures), "--out", str(out), "--device", "cpu"]) == (0, "")
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["format"] == 1 and "outputs" not in written["model"]
    assert all("labels" not in picture for picture in written["pictures"])


# ---- Found by an independent review ---------------------------------------------------------------------------


def test_a_card_written_before_outputs_existed_keeps_its_own_outputs_key(tmp_path):
    """Inferra 0.5 ignored every top-level key it did not know, so such a card ran; it still does."""
    for card in ({"adapter": "detector.py:Detector", "classes": ["cell"], "outputs": ["logits"]},
                 {"format": 1, "adapter": "detector.py:Detector", "outputs": "animal"}):
        spec = read_spec("old", write_model(tmp_path / f"old-{len(card)}", card, CODE))
        assert spec.available and spec.outputs == () and spec.skipped == () and spec.public()["notes"] == []


def test_an_output_of_a_later_kind_is_said_with_the_models_results_and_in_its_check(tmp_path):
    card = {**CARD, "outputs": [{"name": "tumour", "kind": "hologram", "classes": ["t"]}], "options": {"mode": "list"}}
    spec = read_spec("later", write_model(tmp_path / "later", card, CODE))
    note = 'The model\'s card declares the output "tumour" of the kind hologram, which this Inferra does not show.'
    assert spec.outputs == () and spec.public()["notes"] == [note]
    pictures = tmp_path / "pictures"
    pictures.mkdir()
    Image.new("RGB", (30, 20), "white").save(pictures / "white.png")
    out = tmp_path / "check.json"
    assert check([str(tmp_path / "later"), "--pictures", str(pictures), "--out", str(out), "--device", "cpu"]) == (0, "")
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["format"] == 2 and written["model"]["outputs"] == []  # the card declares outputs, so format 2
    assert written["pictures"][0]["labels"] == {} and written["pictures"][0]["warnings"] == [note]
