"""An import cannot make a second annotation set with the label of a set the project lists outside its folder,
such as the "Reference standard" of a project made from a hand-over folder."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import BASE_URL, snapshot
from handover_kit import make_handover
from inferra import sources
from inferra.library import Library
from inferra.project_command import run
from inferra.server import create_app

REFUSED = ('This project already has an annotation set called "Reference standard" outside the project folder, '
           "where Inferra never writes. Choose another label for the imported annotations.")


@pytest.fixture()
def made(tmp_path, monkeypatch):
    """A project made by the project command, the app on its data folder, and a CSV of points for its pictures."""
    data = tmp_path / "data"
    code, answer = run([str(make_handover(tmp_path / "artifacts")), "--data", str(data)])
    assert code == 0, answer
    points = tmp_path / "points.csv"
    points.write_text("image,x,y,class\nplate-01.png,5,6,plaque\n")
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    monkeypatch.setattr(sources, "choose_paths", lambda asked: [points])
    notes = client.post("/api/choose", json={"kind": "annotation-files"}).json()["choice"]
    return {"client": client, "data": data, "project": answer["project"], "folder": Path(answer["folder"]),
            "notes": notes, "models": tmp_path / "models"}


def preview(made, label):
    """The preview of the CSV against the project's pictures, for the set label."""
    return made["client"].post("/api/annotations/preview", json={"annotations": [made["notes"]], "project": made["project"],
                                                                  "set_label": label})


def labels(made):
    """The labels of the sets the project lists, inside and outside its folder."""
    listed = next(p for p in made["client"].get("/api/projects", params={"fresh": 1}).json() if p["id"] == made["project"])
    return [s["label"] for s in listed["sets"]]


@pytest.mark.parametrize("label", ["Reference standard", "reference STANDARD", "  Reference standard "])
def test_the_preview_refuses_the_label_of_an_outside_set(made, label):
    seen = preview(made, label)
    assert seen.status_code == 400 and seen.json()["detail"] == REFUSED
    assert labels(made) == ["Reference standard"]


def test_a_settings_save_with_such_an_import_is_refused_before_anything_is_saved(made):
    pending = preview(made, "Plaque counts").json()["import"]  # previewed under a free label, saved under the taken one
    before = snapshot(made["folder"])
    saved = made["client"].post("/api/projects/settings", json={"project": made["project"], "name": "Renamed plates",
                                                                "imports": [pending], "set_label": "REFERENCE standard"})
    assert saved.status_code == 400 and saved.json()["detail"] == REFUSED
    assert snapshot(made["folder"]) == before  # neither the new name nor a set was written
    assert labels(made) == ["Reference standard"]


def test_the_making_of_a_set_refuses_it_too(made):
    library = Library(made["data"], made["models"], "cpu")
    before = snapshot(made["folder"])
    with pytest.raises(ValueError, match="outside the project folder"):
        library.add_set(made["project"], "reference standard", "marks", None)
    after = snapshot(made["folder"])
    after.pop(".inferra.lock", None)  # the project's lock file, made when the check took the lock, holds nothing
    assert after == before


def test_an_import_under_another_label_is_written_as_before(made):
    pending = preview(made, "Plaque counts").json()["import"]
    saved = made["client"].post("/api/projects/settings", json={"project": made["project"], "name": "Plaque study: plates",
                                                                "imports": [pending], "set_label": "Plaque counts"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["marks"]["written"] == 1
    assert sorted(labels(made)) == ["Plaque counts", "Reference standard"]
    assert json.loads(next((made["folder"] / "annotations" / "plaque-counts").glob("*.marks.json")).read_text(
        encoding="utf-8"))["marks"]
