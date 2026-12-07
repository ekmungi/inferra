"""Shared by the tests of damaged files and broken names: a data folder with a good project and one to damage, and
what the page gets of them."""

import json

import pytest
from conftest import small_picture
from fastapi.testclient import TestClient

from inferra.server import create_app

HALF, NULL = "\ud800", "\x00"  # half of a character pair, which no answer can hold, and one no path can hold
DEEP = "[" * 100_000 + "]" * 100_000
LONG = "D:/" + "a" * 40_000  # longer than any path Windows accepts
GOOD_FILE, BAD_FILE = "project_inferra_20261207a.json", "project_inferra_20261207b.json"
HUMAN = {"path": "annotations/human/", "label": "Human", "format": "marks", "classes": ["plaque"],
         "made_from": "D:/x.json"}
BAD = {"format": 2, "id": "20261207b", "name": "Bad", "note": "A note", "mpp": None,
       "internal": {"images": ["images/"], "other": ["notes.txt"], "annotations": [HUMAN]},
       "external": {"images": ["D:/far/plates/"], "other": ["D:/far/o.txt"],
                    "annotations": [{"path": "D:/far/marks/", "label": "Far", "format": "marks"},
                                    {"path": "D:/far/x.json", "label": "Coco", "format": "coco"}]},
       "models": ["some-model", "D:/far/model"], "layout": {"panes": 1, "line_up": ["some-model"]},
       "another tool's field": "text"}


@pytest.fixture(name="folders")
def good_and_bad(tmp_path):
    """A data folder with a good project and one to damage, each with one picture."""
    data = tmp_path / "data"
    for name in ("good", "bad"):
        small_picture(data / name / "images" / "a.png")
        (data / name / "annotations" / "human").mkdir(parents=True)
    good = {"format": 2, "id": "20261207a", "name": "Good", "internal": {"images": ["images/"]}}
    (data / "good" / GOOD_FILE).write_text(json.dumps(good), encoding="utf-8")
    (data / "bad" / BAD_FILE).write_text(json.dumps(BAD), encoding="utf-8")
    return data


def lists(data):
    """The app's client and the damaged project as listed, once every list has loaded with the good project in it."""
    client = TestClient(create_app(data, data.parent / "models"), base_url="http://127.0.0.1")
    for url in ("/api/media", "/api/models"):
        assert client.get(url).status_code == 200
    projects = client.get("/api/projects").json()
    (good,) = [p for p in projects if p["name"] == "Good"]
    assert good["files"] == 1 and not good["error"] and not good["problems"]
    (bad,) = [p for p in projects if p["name"] != "Good"]
    return client, bad


def in_list(answer):
    """The list in an answer, whether it is the answer itself or one of its fields."""
    return answer if isinstance(answer, list) else next(v for v in answer.values() if isinstance(v, list))


def pictures(client, project):
    """What the page gets when it opens each of the project's pictures, by the picture's name."""
    mine = [m for m in in_list(client.get("/api/media").json()) if m["project"] == project["id"]]
    answers = [client.get(f"/api/media/{m['id']}") for m in mine]
    assert all(a.status_code == 200 for a in answers)
    return {a.json()["name"]: a.json() for a in answers}


def models(client):
    """The models the page gets, by id."""
    return {m["id"]: m for m in in_list(client.get("/api/models").json())}


def broken_name(make):
    """Make a file or folder whose name holds half a character, or skip the test where the disk refuses one."""
    try:
        return make()
    except (OSError, UnicodeError):
        pytest.skip("this disk refuses such names")
