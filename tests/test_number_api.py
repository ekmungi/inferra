"""What the server answers for a project with a number per picture, and for a Python model that gives one."""

from __future__ import annotations

import json

import pytest

from conftest import small_picture, write_model
from handover_kit import change_manifest, make_kind_handover
from inferra.model_check import run as check
from test_label_api import RUN, media_by_name, served

AGE = {"name": "age", "kind": "number", "classes": [], "unit": "years", "low": 0.0, "high": 120.0}
TRUTH = [{"numbers": {"age": 40}}, {"numbers": {"age": 50}}, {"numbers": {"age": 60}}, {}]
ANSWERS = [{"numbers": {"age": {"value": 43.0, "low": 38, "high": 48}}}, {"numbers": {"age": 49}}, None,
           {"numbers": {"age": 70}}]
CODE = '''
class Detector:
    def load(self, folder, device, options):
        self.options = options

    def detect(self, image):
        value = float(image.mean())
        given = {"age": {"value": value, "low": value - 1, "high": value + 1}}
        if self.options.get("undeclared"):
            given = {**given, "weight": 70.0, "colour": "red"}
        return {"numbers": given}
'''
CARD = {"format": 2, "name": "Age", "adapter": "detector.py:Detector", "classes": [], "outputs": [AGE]}


@pytest.fixture
def ages(tmp_path):
    """Four pictures with the reference ages 40, 50, 60 and none, a run that answered three, and the test client."""
    write_model(tmp_path / "models" / "age", CARD, CODE)
    write_model(tmp_path / "models" / "age-more", {**CARD, "options": {"undeclared": True}}, CODE)
    return served(tmp_path, make_kind_handover(tmp_path, [AGE], TRUTH, ANSWERS))


def test_a_picture_gives_its_reference_number_and_its_stored_one(ages):
    client, project = ages
    info = client.get(f"/api/media/{media_by_name(client, project)['pet-01.png']}").json()
    assert info["sets"][0]["numbers"] == {"age": {"value": 40.0}} and info["sets"][0]["outputs"] == [AGE]
    assert info["answers"][0]["numbers"] == {"age": {"value": 43.0, "low": 38.0, "high": 48.0}}
    assert info["answers"][0]["outputs"] == [AGE]


def test_the_number_across_the_projects_pictures(ages):
    client, project = ages
    url, answers = f"/api/projects/{project['id']}/number-table", project["answers"][0]["id"]
    found = client.get(url, params={"answers": answers}).json()
    assert (found["output"], found["unit"], found["model"]) == ("age", "years", RUN)
    assert (found["pictures"], found["compared"], found["mean_error"], found["bias"]) == (4, 2, 2.0, 1.0)
    assert [row["name"] for row in found["rows"][:2]] == ["pet-01.png", "pet-02.png"]
    assert found["reference"]["label"] == "Reference standard"
    assert client.get(url, params={"answers": answers, "output": "weight"}).status_code == 404
    assert client.get(url, params={"answers": "nothing"}).status_code == 404
    assert client.get(url, params={"answers": answers, "reference": "nothing"}).status_code == 404
    assert client.get(f"/api/projects/{project['id']}/label-table", params={"answers": answers}).status_code == 404


def test_numbers_in_two_units_are_not_compared(tmp_path):
    handover = make_kind_handover(tmp_path, [AGE], TRUTH, ANSWERS)
    change_manifest(handover, lambda m: m["models"][0]["answers"].update(outputs=[{**AGE, "unit": "months"}]))
    client, project = served(tmp_path, handover)
    found = client.get(f"/api/projects/{project['id']}/number-table", params={"answers": project["answers"][0]["id"]})
    assert found.status_code == 409 and "years" in found.json()["detail"] and "months" in found.json()["detail"]


def test_a_model_gives_a_number_for_what_it_was_shown(ages):
    client, project = ages
    media = media_by_name(client, project)["pet-01.png"]
    whole = {"media": media, "model": "age", "x": 0, "y": 0, "w": 20, "h": 10}
    found = client.post("/api/detect", json=whole).json()
    assert set(found["numbers"]) == {"age"} and found["whole"] is True and found["warnings"] == []
    assert found["numbers"]["age"]["high"] == pytest.approx(found["numbers"]["age"]["value"] + 1)
    more = client.post("/api/detect", json={**whole, "model": "age-more"}).json()
    assert set(more["numbers"]) == {"age"} and "2 numbers from the model were dropped" in more["warnings"][0]


def test_the_model_check_writes_the_number(tmp_path):
    folder, pictures, out = write_model(tmp_path / "age", CARD, CODE), tmp_path / "pictures", tmp_path / "out.json"
    small_picture(pictures / "a.png")
    assert check([str(folder), "--pictures", str(pictures), "--out", str(out), "--device", "cpu"]) == (0, "")
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["model"]["outputs"] == [AGE] and written["pictures"][0]["numbers"]["age"]["value"] >= 0
