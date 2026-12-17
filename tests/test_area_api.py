"""Areas through the server: a set's map as a picture, a model's areas from a run, stored areas, and their scores."""

from __future__ import annotations

import base64
import io
import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from conftest import write_model
from handover_kit import change_manifest, make_label_handover
from inferra.handover_read import Refusal, read_handed
from inferra.model_check import run as check
from inferra.project_command import run
from inferra.server import create_app

RUN = "exp-001-run-001"
TISSUE = {"name": "tissue", "kind": "areas", "classes": ["tumour", "stroma"]}
# Calls the left half of what it is shown tumour (1) and the right half stroma (2), at half the picture's size
CODE = '''
import numpy as np

class Detector:
    def load(self, folder, device, options):
        self.mode = options.get("mode", "areas")

    def detect(self, image):
        h, w = image.shape[0] // 2, image.shape[1] // 2
        found = np.full((h, w), 2, dtype=np.uint8)
        found[:, : w // 2] = 1
        if self.mode == "odd":
            return {"areas": {"tissue": found.astype(float), "other": found, "flat": [1, 2]}}
        if self.mode == "high":
            return {"areas": {"tissue": np.full((h, w), 9)}}
        return {"objects": [], "areas": {"tissue": found}}
'''
CARD = {"format": 2, "adapter": "detector.py:Detector", "classes": [], "outputs": [TISSUE]}


def write_map(path: Path, array) -> None:
    """Write a map of class numbers as an 8-bit grey PNG."""
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.asarray(array, dtype=np.uint8), "L").save(path)


def area_handover(root: Path) -> Path:
    """A hand-over folder whose first picture (20 by 10) has reference areas at a quarter of its size, tumour on
    the left 8 pixels and stroma on the right 12, and one model's stored areas: tumour left 10, stroma right 10."""
    handover = make_label_handover(root, truth=(None, None), answers={RUN: ("cat", None)})
    reference = np.full((5, 10), 2, dtype=np.uint8)
    reference[:, :4] = 1
    write_map(handover / "ground-truth" / "pet-01.tissue.areas.png", reference)
    marks = {"picture": "pet-01.png", "marks": [], "areas": {"tissue": {"file": "pet-01.tissue.areas.png", "scale": 2}}}
    (handover / "ground-truth" / "pet-01.marks.json").write_text(json.dumps(marks), encoding="utf-8")
    stored = np.full((10, 20), 2, dtype=np.uint8)
    stored[:, :10] = 1
    write_map(handover / "answers" / RUN / "pet-01.tissue.areas.png", stored)
    answer = {"picture": "pet-01.png", "marks": [], "areas": {"tissue": {"file": "pet-01.tissue.areas.png"}}}
    (handover / "answers" / RUN / "pet-01.marks.json").write_text(json.dumps(answer), encoding="utf-8")

    def edit(manifest: dict) -> None:
        manifest["ground_truth"].update(outputs=[TISSUE], area_files=[{"file": "ground-truth/pet-01.tissue.areas.png",
                                                                       "sha256": "1" * 64}])
        manifest["models"][0]["answers"].update(outputs=[TISSUE], area_files=[
            {"file": f"answers/{RUN}/pet-01.tissue.areas.png", "sha256": "2" * 64}])

    change_manifest(handover, edit)
    return handover


@pytest.fixture
def served(tmp_path):
    """A client on the project of the areas hand-over folder with the half-and-half model offered, the project,
    and the first picture's id."""
    handover, data = area_handover(tmp_path), tmp_path / "data"
    code, answer = run([str(handover), "--data", str(data)], clock=lambda: date(2026, 12, 13))
    assert code == 0 and answer["warnings"] == [], answer
    write_model(tmp_path / "models" / "halves", CARD, CODE)
    write_model(tmp_path / "models" / "odd", {**CARD, "options": {"mode": "odd"}}, CODE)
    write_model(tmp_path / "models" / "high", {**CARD, "options": {"mode": "high"}}, CODE)
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url="http://127.0.0.1:8800")
    project = next(p for p in client.get("/api/projects").json() if p["id"] == answer["project"])
    media = {m["name"]: m["id"] for m in client.get("/api/media", params={"project": project["id"]}).json()}
    return client, project, media["pet-01.png"]


def pixels(png: bytes) -> list[list[int]]:
    """The class numbers of a PNG as rows."""
    return np.array(Image.open(io.BytesIO(png))).tolist()


def test_a_picture_says_which_areas_each_set_holds_and_the_map_comes_as_a_picture(served):
    client, project, picture = served
    assert project["sets"][0]["outputs"] == [TISSUE] and project["answers"][0]["outputs"] == [TISSUE]
    info = client.get(f"/api/media/{picture}").json()
    assert info["sets"][0]["areas"]["tissue"].items() >= {"scale": 2.0, "extent": [20.0, 10.0]}.items()
    sent = client.get(f"/api/media/{picture}/areas", params={"set": info["sets"][0]["id"], "output": "tissue"})
    assert sent.status_code == 200 and sent.headers["content-type"] == "image/png"
    assert pixels(sent.content)[0] == [1, 1, 1, 1, 2, 2, 2, 2, 2, 2]


def test_stored_areas_are_compared_with_the_reference_over_the_whole_picture(served):
    client, _, picture = served
    info = client.get(f"/api/media/{picture}").json()
    (stored,) = info["answers"]
    assert stored["areas"]["tissue"].items() >= {"scale": 1.0, "extent": [20.0, 10.0]}.items()
    found = stored["scores"][info["sets"][0]["id"]]["areas"]["tissue"]
    rows = {row["name"]: row for row in found["rows"]}
    # reference tumour 8 of 20 columns, answered 10: shared 8; stroma 12 and 10: shared 10
    assert rows["tumour"]["dice"] == pytest.approx(16 / 18) and rows["tumour"]["iou"] == pytest.approx(8 / 10)
    assert rows["stroma"]["dice"] == pytest.approx(20 / 22) and (rows["tumour"]["reference"], rows["tumour"]["answer"]) == (0.4, 0.5)
    assert found["mean_dice"] == pytest.approx((16 / 18 + 20 / 22) / 2)
    sent = client.get(f"/api/media/{picture}/areas", params={"set": stored["id"], "output": "tissue"})
    assert pixels(sent.content)[0][8:12] == [1, 1, 2, 2]


@pytest.mark.parametrize("params, status", [({"set": "000000000000", "output": "tissue"}, 404),
                                            ({"set": "SET", "output": "other"}, 404), ({"set": "SET"}, 422), ({}, 422)])
def test_the_map_request_refuses_what_it_cannot_send(served, params, status):
    client, project, picture = served
    asked = {key: project["sets"][0]["id"] if value == "SET" else value for key, value in params.items()}
    assert client.get(f"/api/media/{picture}/areas", params=asked).status_code == status
    assert client.get("/api/media/nope/areas", params={"set": "x", "output": "tissue"}).status_code == 404


def detect(client, picture, model, x=0, y=0, w=20, h=10):
    """Run a model on a region of the picture."""
    answer = client.post("/api/detect", json={"media": picture, "model": model, "x": x, "y": y, "w": w, "h": h})
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_a_models_areas_come_packed_with_the_run_and_compared_with_each_set(served):
    client, project, picture = served
    found = detect(client, picture, "halves")
    packed = found["areas"]["tissue"]
    assert packed["region"] == [0, 0, 20, 10] and packed["classes"] == ["tumour", "stroma"]
    assert pixels(base64.b64decode(packed["png"]))[0] == [1, 1, 1, 1, 1, 2, 2, 2, 2, 2]  # at the model's half size
    score = found["scores"][project["sets"][0]["id"]]["areas"]["tissue"]
    assert {row["name"]: round(row["dice"], 4) for row in score["rows"]} == {"tumour": round(16 / 18, 4), "stroma": round(20 / 22, 4)}
    assert found["objects"] == [] and found["warnings"] == []


def test_a_run_on_a_region_keeps_and_compares_only_the_regions_part(served):
    client, project, picture = served
    found = detect(client, picture, "halves", x=0, y=0, w=8, h=10)  # only reference tumour lies here
    packed = found["areas"]["tissue"]
    assert packed["region"] == [0, 0, 8, 10] and set(np.unique(pixels(base64.b64decode(packed["png"])))) == {1}
    rows = found["scores"][project["sets"][0]["id"]]["areas"]["tissue"]["rows"]
    assert [(row["name"], row["dice"]) for row in rows] == [("tumour", 1.0)]


def test_areas_the_card_does_not_declare_or_that_are_no_map_are_dropped_with_a_warning(served):
    client, _, picture = served
    found = detect(client, picture, "odd")
    assert "areas" not in found and found["warnings"] == [
        "3 of the model's areas were dropped, because the model's card declares no areas output of that name or the "
        "map is not a 2-D array of class numbers."]
    high = detect(client, picture, "high")  # the number 9 names no class of the card, so those pixels have none
    assert set(np.unique(pixels(base64.b64decode(high["areas"]["tissue"]["png"])))) == {0}


def test_the_model_check_writes_a_models_areas_whole(tmp_path):
    pictures = tmp_path / "pictures"
    pictures.mkdir()
    Image.new("RGB", (40, 20), "white").save(pictures / "white.png")
    out = tmp_path / "check.json"
    assert check([str(write_model(tmp_path / "halves", CARD, CODE)), "--pictures", str(pictures), "--out", str(out),
                  "--device", "cpu"]) == (0, "")
    written = json.loads(out.read_text(encoding="utf-8"))
    packed = written["pictures"][0]["areas"]["tissue"]
    assert written["format"] == 2 and packed["region"] == [0, 0, 40, 20] and packed["classes"] == ["tumour", "stroma"]
    assert np.array(Image.open(io.BytesIO(base64.b64decode(packed["png"])))).shape == (10, 20)


@pytest.mark.parametrize("edit, said", [
    (lambda m: m["ground_truth"]["area_files"].append({"file": "ground-truth/none.areas.png"}), "1 areas file is missing: ground-truth/none.areas.png"),
    (lambda m: m["ground_truth"]["area_files"][0].update(file="images/pet-01.png"), "is not beside the marks files that name it"),
    (lambda m: m["models"][0]["answers"]["area_files"][0].update(file="../x.png"), "leads outside the hand-over folder"),
    (lambda m: m["ground_truth"].update(area_files="all"), "area_files must be a list"),
])
def test_the_manifests_list_of_areas_files_is_checked(tmp_path, edit, said):
    handover = area_handover(tmp_path)
    change_manifest(handover, edit)
    with pytest.raises(Refusal, match=said):
        read_handed(handover)


def test_a_damaged_areas_file_is_left_out_and_never_fails_a_request(served, tmp_path):
    """Found by an independent review: a file damaged past its header made every request for the picture fail."""
    client, project, picture = served
    for file in (tmp_path / "exports" / "inferra").rglob("*.areas.png"):
        data = file.read_bytes()
        file.write_bytes(data[:36] + b"\x00" + data[37:])
    info = client.get(f"/api/media/{picture}")
    assert info.status_code == 200
    sent = client.get(f"/api/media/{picture}/areas", params={"set": project["sets"][0]["id"], "output": "tissue"})
    assert sent.status_code in (200, 404)  # the map is sent when Pillow reads over the damage, else there is none
    found = client.post("/api/detect", json={"media": picture, "model": "halves", "x": 0, "y": 0, "w": 20, "h": 10})
    assert found.status_code == 200 and "tissue" in found.json()["areas"]


def test_a_cancel_that_names_a_run_stops_that_run_alone(served):
    """The page may cancel a run before its request arrives; a run of another name still gives its answer."""
    client, _, picture = served
    body = {"media": picture, "model": "halves", "x": 0, "y": 0, "w": 20, "h": 10, "group": "press"}
    assert client.post("/api/cancel", params={"run": "first"}).status_code == 200
    assert client.post("/api/detect", json={**body, "run": "first"}).json() == {"cancelled": True}
    assert client.post("/api/detect", json={**body, "run": "second"}).json()["cancelled"] is False
    assert client.post("/api/cancel", params={"run": "x" * 61}).status_code == 422
