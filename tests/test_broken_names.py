"""Files and folders whose own name holds half of a character: they are listed, their lists load, and a picture that
cannot be opened says why."""

import json

from conftest import small_picture, write_model
from damaged_data import (BAD_FILE, DEEP, HALF, broken_name, good_and_bad, in_list, lists, models,  # noqa: F401
                          pictures)

import inferra.plugins as plugins
from inferra.importing import read_all, write_all
from inferra.library import Library


def refusal(client, project, name):
    """Why a picture of the project cannot be opened, as the page shows it."""
    listed = in_list(client.get("/api/media").json())
    (picture,) = [m for m in listed if (m["project"], m["name"]) == (project["id"], name)]
    answer = client.get(f"/api/media/{picture['id']}")
    assert answer.status_code == 422 and client.get(f"/api/media/{picture['id']}/thumbnail").status_code == 422
    return answer.json()["detail"]


def test_a_picture_with_a_broken_name_is_listed_and_says_why_it_does_not_open(folders):
    broken_name(lambda: small_picture(folders / "bad" / "images" / f"b{HALF}.png"))
    client, bad = lists(folders)
    assert bad["files"] == 2 and not bad["error"]
    assert "b?.png cannot be opened" in refusal(client, bad, "images/b?.png")
    assert "Rename" in refusal(client, bad, "images/b?.png")


def test_a_project_folder_with_a_broken_name_is_a_project(folders):
    (folders / "bad" / BAD_FILE).unlink()
    broken_name(lambda: (folders / "bad").rename(folders / f"b{HALF}d"))
    client, bad = lists(folders)
    assert bad["name"] == "B?d" and not bad["error"] and bad["files"] == 1
    assert "Rename" in refusal(client, bad, "images/a.png")


def test_a_project_of_the_old_format_moves_with_its_broken_names(folders):
    (folders / "bad" / BAD_FILE).unlink()
    (folders / "bad" / "project.json").write_text(json.dumps({"format": 1, "name": "Old"}), encoding="utf-8")
    broken_name(lambda: small_picture(folders / "bad" / f"b{HALF}.png"))
    marks = {"marks": [{"x": 1, "y": 2, "cls": "plaque"}]}
    (folders / "bad" / f"b{HALF}.marks.json").write_text(json.dumps(marks), encoding="utf-8")
    _, bad = lists(folders)
    assert not bad["error"] and bad["files"] == 2 and not bad["problems"]
    (moved,) = (folders / "bad" / "annotations").rglob("*.marks.json")
    content = json.loads(moved.read_text(encoding="utf-8"))
    assert content["picture"].endswith(f"b{HALF}.png") and content["marks"] == marks["marks"]


def test_a_damaged_project_in_a_folder_with_a_broken_name_is_listed_with_its_reason(folders):
    (folders / "bad" / BAD_FILE).write_text(DEEP, encoding="utf-8")
    broken_name(lambda: (folders / "bad").rename(folders / f"b{HALF}d"))
    _, bad = lists(folders)
    assert "too deeply" in bad["error"] and bad["id"].startswith("folder-")


def test_two_models_of_one_name_are_told_apart_when_one_is_in_a_folder_with_a_broken_name(folders):
    card, far = {"adapter": "detector.py:Detector"}, folders.parent / f"f{HALF}" / "finder"
    write_model(folders.parent / "models" / "finder", card, "class Detector: pass")
    broken_name(lambda: write_model(far, card, "class Detector: pass"))
    mine = [spec for spec in plugins.list_models(folders.parent / "models", [far]) if not spec.example]
    assert len({spec.id for spec in mine}) == 2 and all(spec.available for spec in mine)


def test_annotation_files_and_models_with_broken_names_do_not_stop_the_lists(folders):
    text = json.dumps({"marks": []})
    broken_name(lambda: (folders / "bad" / "annotations" / "human" / f"x{HALF}.marks.json").write_text(text))
    (folders / "bad" / f"y{HALF}.marks.json").write_text(text)
    write_model(folders.parent / "models" / f"m{HALF}", {"adapter": "detector.py:Detector"}, "class Detector: pass")
    client, bad = lists(folders)
    assert bad["files"] == 1 and not bad["error"]
    assert any(m["name"].startswith("m") and "?" in m["name"] for m in models(client).values())


def test_files_from_a_folder_with_a_broken_name_can_be_imported(folders):
    broken_name(lambda: (folders.parent / f"f{HALF}").mkdir())
    marks = folders.parent / f"f{HALF}" / "a.csv"
    marks.write_text("x,y,class\n1,2,plaque\n", encoding="utf-8")
    library = Library(folders, None, "cpu")
    library.prepare()
    pending = read_all([marks], list(library.listing("20261207b").media), 10)
    write_all(library, "20261207b", pending, 10, False, "Second look")
    client, bad = lists(folders)
    assert [s["label"] for s in pictures(client, bad)["images/a.png"]["sets"]] == ["Second look"]
