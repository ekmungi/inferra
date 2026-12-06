"""Several annotation sets through the API: a picture comes with every set that holds it, a run is scored against
each of them, and a model's id can never look like the page's choice of a set."""

import dataclasses
import json
import shutil
import sys

import pytest
from fastapi.testclient import TestClient

from conftest import BASE_URL
from inferra.annotation_sets import write_document
from inferra.library import Library
from inferra.plugins import list_models, model_id
from inferra.scoring import scored
from inferra.server import create_app

PICTURE = "images/spots.png"
REGION = {"x": 0, "y": 0, "w": 1600, "h": 1200}


def with_outline(mark: dict) -> dict:
    """A mark with a small square outline around its centre."""
    x, y = mark["x"], mark["y"]
    return {**mark, "outline": [[x - 4, y - 4], [x + 4, y - 4], [x + 4, y + 4], [x - 4, y + 4]]}


@pytest.fixture()
def two_sets(demo_data, demo_marks, tmp_path):
    """A copy of the demo data whose picture also has a second set, "Recount", holding the first half of the
    demo's marks with outlines; returns a client on it and both sets' marks."""
    data = tmp_path / "data"
    shutil.copytree(demo_data, data)
    first = json.loads(demo_marks.read_text(encoding="utf-8"))["marks"]
    second = [with_outline(m) for m in first[: len(first) // 2]]
    library = Library(data, None, "cpu")
    project_id = library.listed()[0].project.id
    index = library.add_set(project_id, "Recount", "marks", None)
    write_document(index, PICTURE, {"note": "Counted again.", "distance": 12, "marks": second})
    library.update_set(project_id, dataclasses.replace(index.entry, shape="outlines"))
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    return {"client": client, "first": first, "second": second}


def picture_id(client) -> str:
    """The media id of the demo picture."""
    return next(m["id"] for m in client.get("/api/media").json() if m["name"] == PICTURE)


def test_a_picture_with_two_sets_returns_both_with_their_shapes(two_sets):
    client = two_sets["client"]
    info = client.get(f"/api/media/{picture_id(client)}").json()
    assert [s["label"] for s in info["sets"]] == ["Human annotations", "Recount"]
    assert [s["shape"] for s in info["sets"]] == ["points", "outlines"]
    first, second = info["sets"]
    assert set(first) == {"id", "label", "shape", "note", "distance", "marks"} and first["id"] != second["id"]
    assert len(first["marks"]) == 160 and len(second["marks"]) == 80
    assert second["marks"][0]["outline"] == two_sets["second"][0]["outline"]
    assert (second["note"], second["distance"]) == ("Counted again.", 12)
    # The fields the page read before it knew of sets: the first set's, as points
    assert (info["marks_note"], info["marks_distance"]) == (first["note"], first["distance"])
    assert info["marks"] == [{k: v for k, v in m.items() if k not in ("box", "outline")} for m in first["marks"]]


def test_a_run_is_scored_against_every_set_of_the_picture(two_sets):
    client = two_sets["client"]
    picture = picture_id(client)
    sets = client.get(f"/api/media/{picture}").json()["sets"]
    result = client.post("/api/detect", json={"media": picture, "model": "blob-finder", **REGION}).json()
    first, second = (result["scores"][s["id"]] for s in sets)
    assert {r["name"]: r for r in first["rows"]}["all"]["marked"] == 160
    assert {r["name"]: r for r in second["rows"]}["all"]["marked"] == 80
    for compared in (first, second):
        assert set(compared) == {"rows", "by_class", "distance", "in_region", "mark_paired", "paired"}
        assert len(compared["paired"]) == len(result["objects"]) and len(compared["mark_paired"]) == len(compared["in_region"])
    assert first["in_region"] == list(range(160)) and second["distance"] == 12
    assert sum(second["paired"]) == sum(second["mark_paired"]) <= 80
    # The fields the page read before it knew of sets: the first set's
    assert result["score"]["rows"] == first["rows"] and [o["paired"] for o in result["objects"]] == first["paired"]
    assert not any("outline" in m for m in result["score"]["marks"])


def test_a_video_has_no_sets(client):
    video = next(m["id"] for m in client.get("/api/media").json() if m["kind"] == "video")
    info = client.get(f"/api/media/{video}").json()
    assert info["sets"] == [] and info["marks"] == []
    result = client.post("/api/detect", json={"media": video, "model": "blob-finder", "x": 0, "y": 0, "w": 640, "h": 480}).json()
    assert result["scores"] == {} and "score" not in result


def test_scores_name_the_marks_inside_the_region_by_their_place_in_the_set():
    marks = [{"x": 5.0, "y": 5.0, "cls": "a"}, {"x": 50.0, "y": 50.0, "cls": "a", "outline": [[48, 48], [52, 48], [52, 52]]},
             {"x": 15.0, "y": 15.0, "cls": "a"}]
    result = {"region": [0, 0, 20, 20], "objects": [{"x": 15.5, "y": 15.0, "cls": "a", "score": 0.9}]}
    documents = [{"id": "s1", "label": "A", "shape": "mixed", "note": "", "distance": 3.0, "marks": marks}]
    out = scored(result, documents, ("a",))
    assert out["scores"]["s1"]["in_region"] == [0, 2]
    assert out["scores"]["s1"]["mark_paired"] == [False, True] and out["scores"]["s1"]["paired"] == [True]
    assert result["objects"][0] == {"x": 15.5, "y": 15.0, "cls": "a", "score": 0.9}  # the run's objects are not changed
    assert scored(result, [], ("a",)) == {**result, "scores": {}}


@pytest.mark.parametrize("name, wanted", [("Marks:1a2b3c4d5e6f", "marks-1a2b3c4d5e6f"), ("marks", "marks-model"),
                                          ("Blob-Finder", "blob-finder")])
def test_a_model_folder_named_like_a_set_choice_gets_another_id(name, wanted):
    assert model_id(name) == wanted


@pytest.mark.skipif(sys.platform == "win32", reason="Windows does not allow a colon in a folder name")
def test_a_model_folder_with_a_colon_is_listed_without_it(tmp_path):
    from conftest import write_model

    write_model(tmp_path / "marks:abc", {"name": "Colon", "adapter": "detector.py:Detector"}, "class Detector:\n    pass\n")
    assert "marks-abc" in [spec.id for spec in list_models(tmp_path)]
