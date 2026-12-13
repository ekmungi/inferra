"""Heat maps: what a model's map of strengths becomes, and what the server gives the page for a project with stored
heat maps and for a Python model that gives one."""

from __future__ import annotations

import base64
import io
import json

import numpy as np
import pytest
from PIL import Image

from conftest import small_picture, write_model
from handover_kit import change_manifest, make_kind_handover
from inferra.areas import describe, load_map
from inferra.handover_read import Refusal, read_handed
from inferra.heat_maps import run_heat, shown_heat, strengths
from inferra.model_check import run as check
from inferra.outputs import read_outputs
from inferra.plugins import read_spec
from test_label_api import media_by_name, served

HEAT = {"name": "attention", "kind": "heat", "classes": []}
SCALED = {**HEAT, "name": "dose", "unit": "Gy", "low": 0.0, "high": 20.0}
CODE = '''
import numpy as np


class Detector:
    def load(self, folder, device, options):
        self.options = options

    def detect(self, image):
        height, width = image.shape[:2]
        half = np.zeros((height, width), dtype=np.float32)
        half[:, width // 2:] = 10.0
        given = {"dose": half}
        return {"heat": {**given, "other": half, "dose ": "red"} if self.options.get("undeclared") else given}
'''
CARD = {"format": 2, "name": "Dose", "adapter": "detector.py:Detector", "classes": [], "outputs": [SCALED]}


def one(**more):
    """The heat output a card declares with these keys."""
    (found,), _ = read_outputs([{"name": "dose", "kind": "heat", **more}], "a card")
    return found


def test_whole_numbers_are_strengths_and_others_are_read_on_the_outputs_scale():
    assert strengths(np.array([[0, 128, 300, -4]]), one()).tolist() == [[0, 128, 255, 0]]
    assert strengths(np.array([[0.0, 0.5, 1.0, 7.0, np.nan]]), one()).tolist() == [[0, 128, 255, 255, 0]]
    assert strengths(np.array([[0.0, 10.0, 20.0]]), one(low=0, high=20)).tolist() == [[0, 128, 255]]
    assert strengths(np.array([[0, 10, 20]]), one(low=0, high=20)).tolist() == [[0, 128, 255]]  # values, not strengths
    assert strengths(np.array([[0, 10, 20]], dtype=np.uint8), one(low=0, high=20)).tolist() == [[0, 10, 20]]
    assert strengths(np.array([[False, True]]), one()).tolist() == [[0, 255]]
    assert strengths(np.array([[np.inf, -np.inf]]), one()).tolist() == [[255, 0]]


@pytest.mark.parametrize("given", ["red", [1, 2], [[["a"]]], np.zeros((0, 3)), [[1 + 2j]], [[1], [2, 3]], None])
def test_what_is_no_map_gives_no_strengths(given):
    assert strengths(given, one()) is None


def test_the_ends_of_a_heat_map_are_given_together():
    with pytest.raises(ValueError, match="low and high"):
        read_outputs([{"name": "dose", "kind": "heat", "low": 1}], "a card")


def test_a_large_map_is_sent_smaller_with_its_mean_strengths():
    array = np.zeros((4, 8), dtype=np.uint8)
    array[0, 0] = 200  # one strong pixel of a block of four: taking every second pixel could lose it
    sent = np.array(Image.open(io.BytesIO(shown_heat(array, 4))))
    assert sent.shape == (2, 4) and sent[0, 0] == 50
    assert np.array(Image.open(io.BytesIO(shown_heat(array)))).tolist() == array.tolist()


def png(rows):
    """Rows of strengths as the bytes of an 8-bit grey PNG."""
    out = io.BytesIO()
    Image.fromarray(np.array(rows, dtype=np.uint8), "L").save(out, "PNG")
    return out.getvalue()


@pytest.fixture
def heated(tmp_path):
    """Two pictures, the first with a stored heat map, and the client of a server that lists them."""
    named = {"heat": {"attention": {"file": "pet-01.1.heat.png", "scale": 2}}}
    handover = make_kind_handover(tmp_path, [HEAT], [{}, {}], [named, {"heat": {"attention": {"file": "gone.png"}}}])
    (handover / "answers" / "exp-001-run-001" / "pet-01.1.heat.png").write_bytes(png([[0, 10], [100, 255]]))
    write_model(tmp_path / "models" / "dose", CARD, CODE)
    write_model(tmp_path / "models" / "dose-more", {**CARD, "options": {"undeclared": True}}, CODE)
    return served(tmp_path, handover)


def unversioned(maps):
    """The maps a picture's answer lists without the text that changes with their files, which must be there."""
    assert all(found["version"] for found in maps.values())
    return {name: {key: value for key, value in found.items() if key != "version"} for name, found in maps.items()}


def test_a_map_with_a_colour_palette_is_no_heat_map(tmp_path):
    picture = Image.new("P", (2, 2), 3)
    picture.putpalette([0, 0, 0] * 3 + [255, 255, 255])
    picture.save(tmp_path / "a.png")
    assert load_map(tmp_path / "a.png").tolist() == [[3, 3], [3, 3]]  # as class numbers, its indexes are right
    with pytest.raises(ValueError, match="grey"):
        load_map(tmp_path / "a.png", palette=False)
    assert describe(tmp_path / "a.png", 1.0) and describe(tmp_path / "a.png", 1.0, palette=False) is None


def test_a_changed_map_file_gets_another_version(tmp_path):
    (tmp_path / "a.png").write_bytes(png([[1, 2]]))
    before = describe(tmp_path / "a.png", 1.0)["version"]
    (tmp_path / "a.png").write_bytes(png([[1, 2], [200, 7]]))
    assert describe(tmp_path / "a.png", 1.0)["version"] != before


def test_a_stored_heat_map_is_listed_and_sent(heated):
    client, project = heated
    media = media_by_name(client, project)
    answers = project["answers"][0]["id"]
    first, second = (client.get(f"/api/media/{media[name]}").json() for name in ("pet-01.png", "pet-02.png"))
    assert unversioned(first["answers"][0]["heat"]) == {"attention": {"scale": 2.0, "extent": [4.0, 4.0]}}
    assert first["answers"][0]["outputs"] == [HEAT] and first["sets"][0]["heat"] == {}
    assert second["answers"][0]["heat"] == {}  # its file is not there
    url = f"/api/media/{media['pet-01.png']}/heat"
    sent = client.get(url, params={"set": answers, "output": "attention"})
    assert sent.headers["content-type"] == "image/png"
    assert np.array(Image.open(io.BytesIO(sent.content))).tolist() == [[0, 10], [100, 255]]
    for wrong in ({"set": answers, "output": "dose"}, {"set": "nothing", "output": "attention"}):
        assert client.get(url, params=wrong).status_code == 404
    assert client.get(f"/api/media/{media['pet-01.png']}/areas", params={"set": answers, "output": "attention"}).status_code == 404


def test_a_model_gives_a_heat_map_of_the_region_it_was_run_on(heated):
    client, project = heated
    media = media_by_name(client, project)["pet-01.png"]
    body = {"media": media, "model": "dose", "x": 0, "y": 0, "w": 20, "h": 10}
    found = client.post("/api/detect", json=body).json()
    assert set(found["heat"]) == {"dose"} and found["warnings"] == []
    assert found["heat"]["dose"]["region"] == [0, 0, 20, 10]
    sent = np.array(Image.open(io.BytesIO(base64.b64decode(found["heat"]["dose"]["png"]))))
    assert sent[0, 0] == 0 and sent[0, -1] == 128
    more = client.post("/api/detect", json={**body, "model": "dose-more"}).json()
    assert set(more["heat"]) == {"dose"} and "2 heat maps from the model were dropped" in more["warnings"][0]


def test_the_part_of_a_map_outside_the_region_is_cut_off(tmp_path):
    spec = read_spec("dose", write_model(tmp_path / "dose", CARD, CODE))
    kept, dropped = run_heat({"dose": np.array([[0.0, 20.0]])}, spec, (0, 0, 20, 10), (10, 0, 20, 10))
    assert dropped == 0 and kept["dose"].array.tolist() == [[255]] and kept["dose"].extent == (10, 0, 20, 10)
    assert run_heat(None, spec, (0, 0, 1, 1), (0, 0, 1, 1)) == ({}, 0)
    assert run_heat("red", spec, (0, 0, 1, 1), (0, 0, 1, 1)) == ({}, 1)


def test_the_model_check_writes_a_heat_map_whole(tmp_path):
    folder, pictures, out = write_model(tmp_path / "dose", CARD, CODE), tmp_path / "pictures", tmp_path / "out.json"
    small_picture(pictures / "a.png")
    assert check([str(folder), "--pictures", str(pictures), "--out", str(out), "--device", "cpu"]) == (0, "")
    entry = json.loads(out.read_text(encoding="utf-8"))["pictures"][0]["heat"]["dose"]
    assert entry["region"] == [0, 0, 20, 10] and "classes" not in entry
    assert np.array(Image.open(io.BytesIO(base64.b64decode(entry["png"])))).shape == (10, 20)


def test_a_listed_heat_file_must_be_there_and_beside_its_marks_files(tmp_path):
    handover = make_kind_handover(tmp_path, [HEAT], [{}], [{}])

    def listed(file):
        """Let the model's answers list one heat file."""
        change_manifest(handover, lambda m: m["models"][0]["answers"].update(heat_files=[{"file": file, "sha256": "9" * 64}]))

    listed("answers/exp-001-run-001/pet-01.1.heat.png")
    with pytest.raises(Refusal, match="1 heat map file is missing"):
        read_handed(handover)
    listed("ground-truth/pet-01.1.heat.png")
    with pytest.raises(Refusal, match="not beside the marks files"):
        read_handed(handover)
    (handover / "answers" / "exp-001-run-001" / "pet-01.1.heat.png").write_bytes(png([[1]]))
    listed("answers/exp-001-run-001/pet-01.1.heat.png")
    assert read_handed(handover).skipped == ()
