"""One damaged file affects only itself: the lists of projects, files and models still load, with the good project in
them, and what cannot be used is reported where it is."""

import copy
import json
from pathlib import Path

import pytest
from conftest import write_model
from damaged_data import (BAD, BAD_FILE, DEEP, HALF, LONG, NULL, good_and_bad, lists, models,  # noqa: F401
                          pictures)
from fastapi.testclient import TestClient

import inferra.plugins as plugins
import inferra.project_list as project_list
from inferra.annotation_formats import marks_json
from inferra.importing import read_all, write_all
from inferra.library import Library
from inferra.move_plan import JOURNAL
from inferra.onnx import ADAPTER
from inferra.project_file import read_project, write_project
from inferra.project_list import list_projects, new_project_folder, read_outside
from inferra.scoring import read_marks
from inferra.server import create_app


def places(node, at=()):
    """The place of every text in a project file, as a tuple of keys and positions."""
    if isinstance(node, str):
        return [at]
    items = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
    return [place for key, value in items for place in places(value, (*at, key))]


def spoiled(place, character):
    """The project file with a character put into one text."""
    data = copy.deepcopy(BAD)
    node = data
    for key in place[:-1]:
        node = node[key]
    node[place[-1]] = node[place[-1]][:2] + character + node[place[-1]][2:]
    return json.dumps(data)


def is_entry(place):
    """Whether a place in a project file holds the path of an image, an annotation set or another file."""
    return place[0] in ("internal", "external") and (place[1] != "annotations" or place[-1] == "path")


# ---- Project files ---------------------------------------------------------------------------------


@pytest.mark.parametrize("character", [HALF, NULL], ids=["half", "null"])
@pytest.mark.parametrize("place", places(BAD), ids=lambda place: ".".join(map(str, place)))
def test_odd_text_in_a_project_file_leaves_the_project_open(folders, place, character):
    (folders / "bad" / BAD_FILE).write_text(spoiled(place, character), encoding="utf-8")
    _, bad = lists(folders)
    assert bad["id"] == "20261207b" or place == ("format",)
    assert not bad["error"] and bad["files"] == (0 if place == ("internal", "images", 0) else 1)
    reported = [p for p in bad["problems"] if "null character" in p.get("message", "")]
    assert len(reported) == (1 if character == NULL and is_entry(place) else 0)


@pytest.mark.parametrize("text", [DEEP, json.dumps({**BAD, "mpp": 10**400}), json.dumps({**BAD, "mpp": float("inf")})],
                         ids=["deep", "huge", "infinite"])
def test_odd_json_in_a_project_file_affects_only_its_project(folders, text):
    (folders / "bad" / BAD_FILE).write_text(text, encoding="utf-8")
    _, bad = lists(folders)
    assert bad["mpp"] is None and bool(bad["error"]) == (text == DEEP)
    assert BAD_FILE in bad["error"] or text != DEEP


def test_a_path_that_is_far_too_long_affects_only_its_project(folders):
    (folders / "bad" / BAD_FILE).write_text(json.dumps({**BAD, "models": [LONG]}), encoding="utf-8")
    _, bad = lists(folders)
    assert bad["files"] == 1 and not bad["error"]


def test_odd_text_in_a_project_file_survives_a_save(folders):
    data = {**BAD, "note": f"n{HALF}", "external": {"images": [f"D:/a{NULL}b", f"D:/a{HALF}b"]}}
    (folders / "bad" / BAD_FILE).write_text(json.dumps(data), encoding="utf-8")
    before = read_project(folders / "bad")
    assert before.external.images == (f"D:/a{NULL}b", f"D:/a{HALF}b")
    write_project(before)
    assert read_project(folders / "bad") == before


def test_any_other_failure_of_one_project_stays_with_it(folders, monkeypatch):
    read = project_list.read_folder

    def failing(folder, *rest):
        if folder.name == "bad":
            raise RuntimeError("something nobody foresaw")
        return read(folder, *rest)

    monkeypatch.setattr(project_list, "read_folder", failing)
    bad, good = list_projects(folders, [], {}, {})
    assert bad.project.error == project_list.NOT_READ and [p.message for p in bad.problems] == [project_list.NOT_READ]
    assert good.project.name == "Good" and len(good.media) == 1


# ---- Files beside the project file -----------------------------------------------------------------


def test_an_annotation_file_for_a_picture_that_cannot_exist_is_reported(folders):
    target = folders / "bad" / "annotations" / "human" / "a.marks.json"
    for text in (json.dumps({"picture": f"images/a{HALF}.png", "marks": []}),
                 json.dumps({"picture": f"images/a{NULL}.png", "marks": []}), DEEP):
        target.write_text(text, encoding="utf-8")
        _, bad = lists(folders)
        assert not bad["error"]
        assert any("picture" in p.get("message", "") for p in bad["problems"])


def test_odd_text_and_numbers_in_annotations_leave_the_picture_open(folders):
    marks = {"picture": "images/a.png", "note": f"n{HALF}", "distance": 10**400,
             "marks": [{"x": 1, "y": 2, "cls": f"pla{HALF}que"}, {"x": 3, "y": 4, "cls": f"pla{NULL}que"}]}
    (folders / "bad" / "annotations" / "human" / "a.marks.json").write_text(json.dumps(marks), encoding="utf-8")
    (shown,) = pictures(*lists(folders))["images/a.png"]["sets"]
    assert [m["cls"] for m in shown["marks"]] == ["pla?que", f"pla{NULL}que"]
    assert shown["note"] == "n?" and shown["distance"] == 10


def test_an_annotation_file_that_is_nested_too_deeply_reads_as_none(tmp_path):
    (tmp_path / "a.marks.json").write_text(DEEP, encoding="utf-8")
    assert read_marks(tmp_path / "a.marks.json") is None


def test_a_case_file_keeps_its_record_whatever_its_note_holds(folders):
    for character, shown in ((HALF, "n?"), (NULL, f"n{NULL}")):
        case = {"note": f"n{character}", "seen": {"finder": "seen"}}
        (folders / "bad" / "images" / "a.case.json").write_text(json.dumps(case), encoding="utf-8")
        picture = pictures(*lists(folders))["images/a.png"]
        assert picture["case"]["note"] == shown and picture["case"]["seen"] == {"finder": "seen"}


def test_a_name_with_odd_text_in_a_case_file_leaves_the_lists(folders):
    case = {"note": "n", "seen": {f"fin{HALF}der": "seen", "other": "not seen"}}
    (folders / "bad" / "images" / "a.case.json").write_text(json.dumps(case), encoding="utf-8")
    picture = pictures(*lists(folders))["images/a.png"]
    assert picture["case"]["seen"] == {"fin?der": "seen", "other": "not seen"}


def test_a_damaged_file_beside_a_picture_is_left_out(folders):
    for text in (json.dumps({"mpp": 10**400}), DEEP):
        (folders / "bad" / "images" / "a.case.json").write_text(text, encoding="utf-8")
        (folders / "bad" / "images" / "a.png.json").write_text(text, encoding="utf-8")
        client, bad = lists(folders)
        assert bad["files"] == 1 and not bad["error"]
        assert pictures(client, bad)["images/a.png"]["mpp"] is None


# ---- Models ----------------------------------------------------------------------------------------


def test_a_damaged_model_is_listed_with_its_reason(folders):
    onnx = {"adapter": ADAPTER, "classes": ["spot"]}
    block = {"file": "net.onnx", "decode": [{"class": "spot", "channel": 0, "decoding": "centre_map"}]}
    texts = (json.dumps({"adapter": "detector.py:Detector", "mpp": 10**400}), DEEP,
             json.dumps({**onnx, "onnx": {**block, "scale": 10**400}}),
             json.dumps({**onnx, "onnx": {**block, "mean": [0, 0, 10**400]}}))
    for n, text in enumerate(texts):
        folder = write_model(folders.parent / "models" / f"m{n}", {}, "class Detector: pass")
        (folder / "model.json").write_text(text, encoding="utf-8")
    client, _ = lists(folders)
    mine = [m for m in models(client).values() if m["id"] in ("m0", "m1", "m2", "m3")]
    assert len(mine) == 4 and all(m["error"].startswith("model.json is not valid") for m in mine)
    reasons = {"m0": "positive number", "m1": "too deeply", "m2": "too large", "m3": "too large"}
    assert all(reasons[m["id"]] in m["error"] for m in mine)


def test_any_other_failure_of_one_model_stays_with_it(folders, monkeypatch):
    for name in ("m0", "m1"):
        write_model(folders.parent / "models" / name, {"adapter": "detector.py:Detector"}, "class Detector: pass")
    read_spec = plugins.read_spec

    def failing(model_id, *rest):
        if model_id == "m0":
            raise RuntimeError("something nobody foresaw")
        return read_spec(model_id, *rest)

    monkeypatch.setattr(plugins, "read_spec", failing)
    listed = {spec.id: spec for spec in plugins.list_models(folders.parent / "models")}
    assert not listed["m0"].available and "something nobody foresaw" in listed["m0"].error
    assert listed["m1"].available


def test_a_model_folder_that_cannot_be_reached_is_missing_and_the_lists_load(folders, monkeypatch):
    far = write_model(folders.parent / "far" / "finder", {"adapter": "detector.py:Detector"}, "class Detector: pass")
    (folders / "bad" / BAD_FILE).write_text(json.dumps({**BAD, "models": [str(far)]}), encoding="utf-8")
    (folders / ".sources.json").write_text(json.dumps({"models": [str(far)]}), encoding="utf-8")
    is_file = Path.is_file

    def refusing(path, *rest):
        if far in path.parents:
            raise PermissionError(13, "Access is denied", str(path))
        return is_file(path, *rest)

    monkeypatch.setattr(Path, "is_file", refusing)
    client, bad = lists(folders)
    assert str(far) in [p["path"] for p in bad["problems"] if p["kind"] == "model"]
    assert "finder" not in models(client)


def test_odd_text_in_a_model_card_leaves_the_model_usable(folders):
    card = {"name": f"F{HALF}", "adapter": "detector.py:Detector", "options": {"separator": NULL},
            "classes": [f"pla{HALF}que"], "colors": {f"pla{HALF}que": "#112233"}}
    write_model(folders.parent / "models" / "finder", card, "class Detector: pass")
    client, _ = lists(folders)
    finder = models(client)["finder"]
    assert finder["name"] == "F?" and finder["available"]
    assert finder["classes"] == ["pla?que"] and finder["colors"]["pla?que"] == "#112233"


# ---- Inferra's own files and older data ------------------------------------------------------------


def test_a_damaged_project_of_the_old_format_does_not_stop_the_start(folders):
    (folders / "bad" / BAD_FILE).unlink()
    (folders / "bad" / "project.json").write_text(DEEP, encoding="utf-8")
    _, bad = lists(folders)
    assert "project.json" in bad["error"]


def test_a_project_of_the_old_format_keeps_an_annotation_file_that_cannot_be_read(folders):
    (folders / "bad" / BAD_FILE).unlink()
    (folders / "bad" / "project.json").write_text(json.dumps({"format": 1, "name": "Old"}), encoding="utf-8")
    (folders / "bad" / "images" / "a.marks.json").write_text(DEEP, encoding="utf-8")
    lists(folders)
    assert [p.read_text(encoding="utf-8") for p in (folders / "bad").rglob("*.marks.json")] == [DEEP]


@pytest.mark.parametrize("character", [HALF, NULL], ids=["half", "null"])
def test_odd_text_in_a_project_of_the_old_format_moves_with_it(folders, character):
    (folders / "bad" / BAD_FILE).unlink()
    old = {"format": 1, "name": "Old", "note": f"n{character}", "files": [f"D:/a{character}b/"],
           "layout": {"line_up": [f"m{character}"]}}
    (folders / "bad" / "project.json").write_text(json.dumps(old), encoding="utf-8")
    _, bad = lists(folders)
    assert not bad["error"] and bad["files"] == 1 and bad["name"] == "Old"


def test_damaged_lists_of_inferra_0_1_do_not_stop_the_start(folders):
    (folders / "bad" / BAD_FILE).unlink()
    (folders / "good" / "layout.json").write_text(DEEP, encoding="utf-8")
    for name in (".sources.json", "layout.json"):
        (folders / name).write_text(DEEP, encoding="utf-8")
        (folders / "bad" / name).write_text(DEEP, encoding="utf-8")
    _, bad = lists(folders)
    assert bad["files"] == 1 and not bad["error"]


def test_a_damaged_record_of_a_move_affects_only_its_project(folders):
    (folders / "bad" / JOURNAL).write_text(DEEP, encoding="utf-8")
    _, bad = lists(folders)
    assert "unfinished move" in bad["error"] and JOURNAL in bad["error"]


def test_a_damaged_entry_in_the_list_of_outside_folders_leaves_the_others(folders, tmp_path):
    far = tmp_path / "far"
    far.mkdir()
    for odd in (f"D:/a{NULL}b", f"D:/a{HALF}b", LONG):
        (folders / ".projects.json").write_text(json.dumps({"outside": [odd, str(far)]}), encoding="utf-8")
        assert far.resolve() in read_outside(folders)
        client = TestClient(create_app(folders, None), base_url="http://127.0.0.1")
        assert "Good" in [p["name"] for p in client.get("/api/projects").json()]


def test_a_damaged_list_of_outside_folders_is_kept_and_does_not_stop_the_start(folders):
    (folders / ".projects.json").write_text(DEEP, encoding="utf-8")
    lists(folders)
    assert read_outside(folders) == [] and (folders / ".projects.json").read_text(encoding="utf-8") == DEEP


# ---- Imports ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("name, text, stored", [
    ("a.csv", f"x,y,class\n1,2,pla{NULL}que\n", f"pla{NULL}que"),
    ("a.geojson", json.dumps([{"type": "Feature", "geometry": {"type": "Point", "coordinates": [1, 2]},
                               "properties": {"classification": {"name": f"pla{HALF}que"}}}]), f"pla{HALF}que"),
    ("a.json", json.dumps({"images": [{"id": 1, "file_name": "a.png"}, {"id": 2, "file_name": f"b{HALF}.png"}],
                           "categories": [{"id": 1, "name": f"pla{HALF}que"}],
                           "annotations": [{"image_id": 1, "category_id": 1, "bbox": [1, 1, 5, 5]}]}),
     f"pla{HALF}que")],
    ids=["csv", "geojson", "coco"])
def test_an_imported_class_with_odd_text_is_stored_and_shown(folders, name, text, stored):
    (folders.parent / name).write_text(text, encoding="utf-8")
    library = Library(folders, None, "cpu")
    library.prepare()
    media = list(library.listing("20261207b").media)
    write_all(library, "20261207b", read_all([folders.parent / name], media, 10), 10, False, "Human")
    client, bad = lists(folders)
    (shown,) = pictures(client, bad)["images/a.png"]["sets"]
    assert [m["cls"] for m in shown["marks"]] == [stored.replace(HALF, "?")]


def test_a_distance_that_is_not_a_number_is_left_out_of_an_import(tmp_path):
    path = tmp_path / "a.marks.json"
    path.write_text(json.dumps({"distance": True, "marks": [{"x": 1, "y": 2, "cls": "plaque"}]}), encoding="utf-8")
    (entry,) = marks_json.read(path, None).entries
    assert entry.distance is None and len(entry.marks) == 1


def test_a_new_project_keeps_a_note_with_odd_text(tmp_path):
    made = new_project_folder(tmp_path / "data", "Plates", "20261207a", note=f"n{HALF}")
    assert read_project(made.folder) == made
