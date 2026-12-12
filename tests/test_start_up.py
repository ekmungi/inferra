"""Start-up preparation: an Inferra 0.2 data folder moves to format 2 once, a failed or interrupted move is put
back without losing a file, and Inferra 0.1's projects are gathered only on a first start over 0.1 data."""

import json
from datetime import date

import pytest

import inferra.move_v1 as move_v1
from conftest import format1_project, small_picture, snapshot
from inferra.migration import OLD_PROJECT_FILE, prepare_projects
from inferra.library import Library
from inferra.move_v1 import JOURNAL, MoveFailed, move_project
from inferra.project_file import project_files, read_project
from inferra.project_list import LIST_FILE, read_outside
from inferra.projects import PROJECT_FILE
from inferra.scoring import read_marks
from inferra.sources import media_id

DAY = date(2026, 12, 6)


def marks_file(path, marks, distance=10):
    """A marks file as Inferra 0.2 wrote one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"note": "", "distance": distance, "marks": [{"x": x, "y": y, "cls": cls} for x, y, cls in marks]}
    path.write_text(json.dumps(body, indent=1), encoding="utf-8")
    return path


def data_folder_0_2(root):
    """A data folder shaped as Inferra 0.2 left it: the demo, a folder with pictures and marks beside them (one in a
    subfolder), a folder whose project.json lists outside pictures with their marks in marks/, a project outside the
    data folder, the open list, thumbnails and the demo mark. Returns the data folder and the outside folders."""
    data, far = root / "data", root / "far"
    demo = format1_project(data / "demo", models=["blob-finder"])
    small_picture(demo / "spots.png")
    marks_file(demo / "spots.marks.json", [(10, 12, "dark spot"), (40, 41, "light spot")], distance=8)
    (demo / "moving-spots.mp4").write_bytes(b"a video Inferra never opens in this test")
    inflammation = format1_project(data / "inflammation", layout={"panes": 2})
    small_picture(inflammation / "tile.png")
    (inflammation / "tile.case.json").write_text('{"note": "", "seen": {}}', encoding="utf-8")
    marks_file(inflammation / "tile.marks.json", [(1, 2, "cell")])
    small_picture(inflammation / "sub" / "deep.png")
    marks_file(inflammation / "sub" / "deep.marks.json", [(3, 4, "cell")])
    plates = far / "plates"
    small_picture(plates / "p1.png")
    viral = format1_project(data / "Viral plaques", files=[str(plates)], models=["blob-finder"])
    marks_file(viral / "marks" / f"p1-{media_id(plates / 'p1.png')}.marks.json", [(5, 6, "plaque")])
    outside = format1_project(far / "wells")
    small_picture(outside / "w.png")
    marks_file(outside / "w.marks.json", [(7, 8, "well")])
    (data / LIST_FILE).write_text(json.dumps({"open": [str(demo), str(inflammation), str(viral), str(outside)]}))
    (data / ".thumbnails").mkdir()
    (data / ".thumbnails" / "x.jpg").write_bytes(b"jpeg")
    (data / ".demo-made").write_text("made once", encoding="utf-8")
    return data, plates, outside


def library(root):
    """A Library on root/data, prepared as the server prepares it at start, on DAY."""
    lib = Library(root / "data", root / "models", device="cpu", clock=lambda: DAY)
    lib.prepare()
    return lib


def test_a_0_2_data_folder_moves_to_format_2_and_keeps_every_annotation(tmp_path):
    data, plates, outside = data_folder_0_2(tmp_path)
    originals = {"images/spots.png": read_marks(data / "demo" / "spots.marks.json"),
                 "images/tile.png": read_marks(data / "inflammation" / "tile.marks.json"),
                 "sub/deep.png": read_marks(data / "inflammation" / "sub" / "deep.marks.json"),
                 "plates/p1.png": read_marks(next((data / "Viral plaques" / "marks").glob("*.marks.json"))),
                 "images/w.png": read_marks(outside / "w.marks.json")}
    far_before = snapshot(plates)
    lib = library(tmp_path)
    shown = {p["name"]: p for p in lib.projects()}
    assert shown["Wells"]["error"] == OLD_PROJECT_FILE  # start-up leaves outside folders as they are
    lib.open_project(outside)  # opening it again moves it
    listed = {p["name"]: p for p in lib.projects()}
    assert sorted(listed) == ["Demo", "Inflammation", "Viral plaques", "Wells"]
    assert sorted(p["id"] for p in listed.values()) == ["20261206a", "20261206b", "20261206c", "20261206d"]
    assert all(p["error"] == "" and p["problems"] == [] for p in listed.values())
    assert [p["inside_data"] for p in (listed["Demo"], listed["Wells"])] == [True, False]
    marks = {m.name: lib.marks(m.id) for m in lib.media().values() if m.kind != "video"}
    assert marks == originals  # counts and scores cannot change
    for folder in (data / "demo", data / "inflammation", data / "Viral plaques", outside):
        assert (folder / "project.json.v1").is_file() and len(project_files(folder)) == 1
    assert (data / "demo" / "images" / "moving-spots.mp4").is_file() and snapshot(plates) == far_before
    assert json.loads((data / LIST_FILE).read_text()) == {"outside": [str(outside.resolve())], "known": {
        str(outside.resolve()): {"code": listed["Wells"]["id"], "export_id": None}}}
    assert (data / ".thumbnails" / "x.jpg").is_file() and (data / ".demo-made").is_file()


def test_a_second_start_changes_nothing(tmp_path):
    data, _, outside = data_folder_0_2(tmp_path)
    first = library(tmp_path).projects()
    before, far_before = snapshot(data), snapshot(outside)
    assert library(tmp_path).projects() == first
    assert snapshot(data) == before and snapshot(outside) == far_before


def test_a_failed_move_is_put_back_and_the_other_projects_still_move(tmp_path, monkeypatch):
    data, _, _ = data_folder_0_2(tmp_path)
    before = snapshot(data / "inflammation")
    real = move_v1._rename

    def locked(source, target):
        if source.name == "tile.png":
            raise PermissionError(13, "The file is in use by another program", str(source))
        return real(source, target)

    monkeypatch.setattr(move_v1, "_rename", locked)
    lib = library(tmp_path)
    listed = {p["folder"]: p for p in lib.projects()}
    held = listed[str(data / "inflammation")]
    assert "in use" in held["error"] and held["problems"][0]["section"] == "project"
    assert snapshot(data / "inflammation") == before and not (data / "inflammation" / JOURNAL).exists()
    assert sum(not p["error"] for p in listed.values()) == 2  # the others in the data folder moved
    monkeypatch.undo()
    again = {p["folder"]: p for p in library(tmp_path).projects()}
    assert again[str(data / "inflammation")]["error"] == "" and (data / "inflammation" / "images" / "tile.png").is_file()


def test_an_interrupted_move_is_put_back_at_the_next_start_and_then_moved(tmp_path, monkeypatch):
    data = tmp_path / "data"
    folder = format1_project(data / "plates")
    for name in ("a.png", "b.png", "c.png"):
        small_picture(folder / name)
    marks_file(folder / "a.marks.json", [(1, 2, "plaque")])
    (data / LIST_FILE).write_text(json.dumps({"outside": []}))
    real, calls = move_v1._rename, {"n": 0}

    def stuck(source, target):  # the third rename fails, and so does putting back the second
        calls["n"] += 1
        if calls["n"] in (3, 4):
            raise PermissionError(13, "The file is in use by another program", str(source))
        return real(source, target)

    monkeypatch.setattr(move_v1, "_rename", stuck)
    with pytest.raises(MoveFailed) as failed:
        move_project(folder, "20261205a")
    assert failed.value.left_behind
    monkeypatch.undo()
    assert (folder / JOURNAL).is_file()
    (listed,) = library(tmp_path).projects()
    assert listed["error"] == "" and not (folder / JOURNAL).exists()
    assert (folder / "images" / "a.png").is_file() and (folder / "project.json.v1").is_file()


def test_inferra_0_1_projects_are_gathered_only_on_a_first_start_without_a_list(tmp_path):
    data = tmp_path / "data"
    small_picture(data / "plain" / "a.png")
    (data / LIST_FILE).write_text(json.dumps({"outside": []}))  # Inferra 0.2 or later has started here
    before = snapshot(data / "plain")
    prepare_projects(data, [], DAY)
    after = snapshot(data / "plain")
    (made,) = [name for name in after if name.startswith("project_inferra_")]
    after.pop(made)
    assert after == before and read_project(data / "plain").internal.images == ("./",)  # adopted, nothing moved
    fresh = tmp_path / "fresh"
    small_picture(fresh / "old" / "a.png")  # Inferra 0.1 left a project folder and no list
    prepare_projects(fresh, [], DAY)
    assert (fresh / "old" / "images" / "a.png").is_file() and (fresh / "old" / "project.json.v1").is_file()
    assert read_outside(fresh) == [] and (fresh / LIST_FILE).is_file()


def test_an_unreadable_list_is_left_as_it_is_and_the_data_folder_is_listed(tmp_path):
    data = tmp_path / "data"
    small_picture(data / "kept" / "a.png")
    (data / LIST_FILE).write_text("broken")
    assert [p["name"] for p in library(tmp_path).projects()] == ["Kept"]
    assert (data / LIST_FILE).read_text() == "broken" and not (data / "kept" / PROJECT_FILE).exists()


def test_a_folder_that_cannot_get_a_code_today_is_shown_with_the_reason(tmp_path):
    data = tmp_path / "data"
    for letter in "abcdefghijklmnopqrstuvwxyz":
        folder = data / f"p-{letter}"
        folder.mkdir(parents=True)
        (folder / f"project_inferra_20261206{letter}.json").write_text(
            json.dumps({"format": 2, "id": f"20261206{letter}", "name": f"P {letter}"}), encoding="utf-8")
    late = format1_project(data / "zz-late")
    (data / LIST_FILE).write_text(json.dumps({"outside": []}))
    failures = prepare_projects(data, [], DAY)
    assert "26 projects" in failures[late] and (late / PROJECT_FILE).is_file()


def test_an_outside_format_1_folder_is_left_as_it_is_at_start_and_moved_when_opened_again(tmp_path):
    data = tmp_path / "data"  # a copy of a data folder
    original = format1_project(tmp_path / "original" / "wells")
    small_picture(original / "w.png")
    marks_file(original / "w.marks.json", [(7, 8, "well")])
    (data / LIST_FILE).parent.mkdir(parents=True)
    (data / LIST_FILE).write_text(json.dumps({"outside": [str(original)]}))  # a copy pointing back at the original
    before = snapshot(original)
    lib = library(tmp_path)
    assert snapshot(original) == before
    (listed,) = lib.projects()
    assert listed["error"] == OLD_PROJECT_FILE and listed["problems"][0]["message"] == OLD_PROJECT_FILE
    assert "old project file" in OLD_PROJECT_FILE and "Open a project folder" in OLD_PROJECT_FILE
    code = lib.open_project(original)
    assert (original / "images" / "w.png").is_file() and len(project_files(original)) == 1
    assert [p["id"] for p in lib.projects()] == [code] and lib.projects()[0]["error"] == ""
