"""Projects in the library: format 1 project.json (kept for the move), the projects listed from format 2 files,
format 1 projects moved at start, their annotation sets, and adding files and models to a project."""

import json
from dataclasses import replace

import pytest

import inferra.migration as migration
from conftest import format1_project, small_picture, snapshot, write_model
from inferra.annotation_sets import write_document
from inferra.library import Library
from inferra.move_v1 import MoveFailed
from inferra.project_file import is_code, read_project as read_v2, write_project as write_v2
from inferra.project_list import new_project_folder
from inferra.projects import PROJECT_FILE, Project, project_name, read_project, write_project
from inferra.scoring import read_marks

DETECTOR = "class Detector:\n    def detect(self, image):\n        return []\n"


def picture(path, size=(20, 10)):
    """A small white picture at path."""
    return small_picture(path, size)


def library(tmp_path, **options):
    """A Library on tmp_path/data, prepared as the server prepares it at start."""
    lib = Library(tmp_path / "data", tmp_path / "models", device="cpu", **options)
    lib.prepare()
    return lib


def marks_file(path, marks, distance=10):
    """A marks file as Inferra 0.2 wrote one beside a picture."""
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"note": "", "distance": distance, "marks": [{"x": x, "y": y, "cls": cls} for x, y, cls in marks]}
    path.write_text(json.dumps(body, indent=1), encoding="utf-8")
    return path


def raising(error):
    """A stand-in that raises error whatever it is given."""
    def fail(*args, **kwargs):
        raise error
    return fail


# ---- Format 1 project.json, read only to move it ------------------------------------------------------

def test_a_project_file_keeps_what_it_was_given(tmp_path):
    project = Project(tmp_path, "Viral plaques", note="plates", mpp=4.5, files=("D:/plates",), models=("counter",),
                      layout={"panes": 1, "line_up": ["counter"]})
    write_project(project)
    assert read_project(tmp_path) == project
    assert json.loads((tmp_path / PROJECT_FILE).read_text())["format"] == 1


def test_a_folder_without_a_project_file_reads_as_an_empty_project_named_after_it(tmp_path):
    folder = tmp_path / "car-tracking"
    folder.mkdir()
    assert read_project(folder) == Project(folder, "Car tracking")


def test_a_damaged_project_file_is_shown_with_its_reason_and_never_overwritten(tmp_path):
    (tmp_path / PROJECT_FILE).write_text("{not json")
    project = read_project(tmp_path)
    assert "cannot be read" in project.error
    with pytest.raises(ValueError, match="Repair or delete"):
        write_project(replace(project, files=("D:/x.png",)))
    assert (tmp_path / PROJECT_FILE).read_text() == "{not json"


def test_unusable_fields_are_dropped_when_read(tmp_path):
    (tmp_path / PROJECT_FILE).write_text(json.dumps({"name": "", "mpp": -1, "files": ["a", 3, "a", ""],
                                                     "models": ["Counter", "C:/models/x"], "layout": {"panes": 3}}))
    project = read_project(tmp_path)
    assert project.name == project_name(tmp_path.name)
    assert project.mpp is None and project.files == ("a",) and project.layout == {}
    assert project.models == ("counter", "C:/models/x")


# ---- The library on format 2 ----------------------------------------------------------------------------

def test_every_project_in_the_data_folder_is_listed_by_its_code_and_name(tmp_path):
    data = tmp_path / "data"
    new_project_folder(data, "Demo", "20261201a")
    picture(data / "apples" / "a.png")  # a plain folder: adopted at start
    lib = library(tmp_path)
    assert [(p["name"], p["inside_data"]) for p in lib.projects()] == [("Apples", True), ("Demo", True)]
    assert all(is_code(p["id"]) for p in lib.projects())
    assert set(lib.projects()[0]) == {"id", "name", "note", "folder", "mpp", "files", "kinds", "cover", "models", "layout",
                                      "error", "sets", "answers", "problems", "inside_data", "unchecked"}


def test_format_1_projects_move_on_start_and_keep_their_annotations(tmp_path):
    data = tmp_path / "data"
    folder = format1_project(data / "inflammation", name="Inflammation")
    picture(folder / "tile.png")
    original = read_marks(marks_file(folder / "tile.marks.json", [(1, 2, "cell"), (5, 6, "cell")], distance=9))
    (data / ".projects.json").write_text(json.dumps({"open": [str(folder)]}))  # a 0.2 data folder has its list
    lib = library(tmp_path)
    (item,) = lib.media().values()
    assert item.name == "images/tile.png" and lib.marks(item.id) == original  # counts and scores cannot change
    assert (folder / "project.json.v1").is_file() and not (folder / PROJECT_FILE).exists()
    before = snapshot(data)
    assert library(tmp_path).projects() == lib.projects()  # a second start moves nothing and writes nothing
    assert snapshot(data) == before


def test_inferra_0_1_projects_are_gathered_then_moved(tmp_path):
    data, models = tmp_path / "data", tmp_path / "models"
    picture(data / "inflammation" / "tile.png")
    (data / "inflammation" / "layout.json").write_text(json.dumps({"panes": 4, "line_up": ["marks", "nuclei"]}))
    picture(data / "demo" / "spots.png")
    elsewhere = picture(tmp_path / "far" / "car.png")
    (data / ".sources.json").write_text(json.dumps({"media": [{"project": "traffic", "path": str(elsewhere)}],
                                                    "models": []}))
    write_model(models / "nuclei", {"adapter": "detector.py:Detector", "projects": ["Inflammation"]}, DETECTOR)
    write_model(models / "anything", {"adapter": "detector.py:Detector"}, DETECTOR)
    lib = library(tmp_path)
    listed = {p["name"]: p for p in lib.projects()}
    assert sorted(listed) == ["Demo", "Inflammation", "Traffic"]
    assert listed["Inflammation"]["models"] == ["nuclei", "anything"]
    assert listed["Inflammation"]["layout"] == {"panes": 4, "line_up": ["marks", "nuclei"]}
    assert listed["Inflammation"]["files"] == 1 and (data / "inflammation" / "images" / "tile.png").is_file()
    assert listed["Demo"]["models"] == ["anything", "blob-finder"]  # the example model stays in the demonstration
    assert listed["Traffic"]["files"] == 1 and read_v2(data / "traffic").external.images == (str(elsewhere),)
    assert (data / "inflammation" / "layout.json").is_file() and (data / ".sources.json").is_file()  # nothing deleted
    assert (data / "inflammation" / "project.json.v1").is_file()
    before = snapshot(data)
    assert library(tmp_path).projects() == lib.projects()  # a second start gathers and moves nothing
    assert snapshot(data) == before


def test_a_failed_move_on_start_leaves_the_project_as_it_was_and_says_why(tmp_path, monkeypatch, caplog):
    data = tmp_path / "data"
    folder = format1_project(data / "plates")
    picture(folder / "b.png")
    (data / ".projects.json").write_text(json.dumps({"open": [str(folder)]}))
    before = snapshot(folder)
    monkeypatch.setattr(migration, "move_project", raising(MoveFailed("The file b.png is in use by another program.", ())))
    (listed,) = library(tmp_path).projects()
    assert "in use" in listed["error"] and any("in use" in p.get("message", "") for p in listed["problems"])
    assert snapshot(folder) == before and (folder / PROJECT_FILE).is_file() and "in use" in caplog.text


def test_missing_items_and_problems_reach_the_project_list(tmp_path):
    data = tmp_path / "data"
    plates = new_project_folder(data, "Plates", "20261206a", models=("plaque-counter",))
    write_v2(replace(plates, internal=replace(plates.internal, images=("images/", "gone.png"))))
    broken = data / "Broken"
    broken.mkdir()
    (broken / "project_inferra_20261206b.json").write_text("{not json", encoding="utf-8")
    listed = {p["folder"]: p for p in library(tmp_path).projects()}
    assert listed[str(data / "Plates")]["problems"] == [
        {"section": "internal", "kind": "images", "path": str(data / "Plates" / "gone.png")},
        {"section": "models", "kind": "model", "path": str(tmp_path / "models" / "plaque-counter")}]
    (problem,) = listed[str(broken)]["problems"]
    assert problem["section"] == "project" and "cannot be read" in problem["message"] and listed[str(broken)]["error"]


def test_a_picture_without_its_own_resolution_takes_the_projects(tmp_path):
    data = tmp_path / "data"
    project = new_project_folder(data, "Cells", "20261206a", mpp=0.5)
    picture(data / "Cells" / "images" / "tile.png")
    lib = library(tmp_path)
    (media_id,) = lib.media(project.id)
    assert lib.source(media_id).mpp == 0.5


def test_a_picture_shows_the_annotations_of_every_set_that_holds_it(tmp_path):
    data = tmp_path / "data"
    project = new_project_folder(data, "Plates", "20261206a")
    picture(data / "Plates" / "images" / "a.png")
    picture(data / "Plates" / "images" / "b.png")
    lib = library(tmp_path)
    first = lib.add_set(project.id, "Human annotations", "marks", None)
    write_document(first, "images/a.png", {"note": "By A.", "distance": 7, "marks": [{"x": 1, "y": 2, "cls": "plaque"}]})
    second = lib.add_set(project.id, "Second look", "csv", "D:/points.csv")
    write_document(second, "images/a.png", {"note": "", "distance": 10, "marks": []})
    lib.forget_scan()
    ids = {m.name: m.id for m in lib.media().values()}
    shown = lib.annotations(ids["images/a.png"])
    assert [(s["id"], s["label"], s["shape"], s["note"], len(s["marks"])) for s in shown] == [
        (first.id, "Human annotations", "points", "By A.", 1), (second.id, "Second look", "points", "", 0)]
    assert lib.marks(ids["images/a.png"])["distance"] == 7 and lib.marks(ids["images/a.png"], second.id)["marks"] == []
    assert lib.is_marked(ids["images/a.png"]) and not lib.is_marked(ids["images/b.png"])
    assert lib.annotations(ids["images/b.png"]) == [] and lib.marks(ids["images/b.png"]) is None
    assert lib.set_for(project.id, "second LOOK").id == second.id and lib.set_for(project.id, "Nothing") is None
    lib.update_set(project.id, replace(second.entry, classes=("plaque",)))
    assert read_v2(data / "Plates").internal.annotations[1].classes == ("plaque",)
    (listed,) = lib.projects()
    assert listed["sets"][1] == {"id": second.id, "label": "Second look", "shape": "points", "format": "csv",
                                 "section": "internal", "classes": ["plaque"], "outputs": []}


def test_files_inside_the_folder_become_internal_entries_and_others_external_ones(tmp_path):
    data = tmp_path / "data"
    project = new_project_folder(data, "Traffic", "20261206a")
    folder = tmp_path / "shots"
    picture(folder / "a.png")
    picture(folder / "sub" / "b.jpg")
    picture(folder / ".hidden" / "c.png")
    (folder / "notes.txt").write_text("not a picture")
    single = picture(tmp_path / "single.png")
    picture(data / "Traffic" / "more" / "d.png")
    lib = library(tmp_path)
    done = lib.add_files(project.id, [folder, single, data / "Traffic" / "more"])
    assert done.added == 4 and done.refused == []
    assert sorted(m.name for m in lib.media(project.id).values()) == ["more/d.png", "shots/a.png", "shots/sub/b.jpg",
                                                                        "single.png"]
    stored = read_v2(data / "Traffic")
    assert stored.internal.images == ("images/", "more/")
    assert stored.external.images == (folder.resolve().as_posix() + "/", single.resolve().as_posix())
    assert lib.add_files(project.id, [folder]).added == 0  # added before


def test_paths_that_cannot_be_added_are_refused_with_a_reason(tmp_path):
    data = tmp_path / "data"
    project = new_project_folder(data, "Demo", "20261206a")
    covered = picture(data / "Demo" / "images" / "x.png")
    text = tmp_path / "notes.txt"
    text.write_text("no")
    lib = library(tmp_path)
    done = lib.add_files(project.id, [tmp_path / "missing", text, covered])
    assert done.added == 0 and len(done.refused) == 3
    assert "not found" in done.refused[0] and "not a picture" in done.refused[1] and "already" in done.refused[2]
    assert read_v2(data / "Demo") == project


def test_a_model_folder_kept_elsewhere_is_offered_by_its_project(tmp_path):
    data = tmp_path / "data"
    project = new_project_folder(data, "plates", "20261206a")
    folder = write_model(tmp_path / "far" / "Counter", {"adapter": "detector.py:Detector"}, DETECTOR)
    lib = library(tmp_path)
    lib.add_model_to(project.id, folder)
    assert read_v2(data / "plates").models == (str(folder.resolve()),)
    assert "counter" in {spec.id for spec in lib.models()}
    assert {p["id"]: p for p in lib.projects()}[project.id]["models"] == ["counter"]


def test_a_project_is_named_by_its_id_and_an_unknown_id_is_not_found(tmp_path):
    from fastapi import HTTPException

    data = tmp_path / "data"
    project = new_project_folder(data, "Plates", "20261206a")
    lib = library(tmp_path)
    assert lib.project(project.id).name == "Plates" and [x.project.id for x in lib.listed()] == [project.id]
    with pytest.raises(HTTPException):
        lib.project("20261206z")


def test_two_sets_added_to_one_project_at_once_both_stay(tmp_path, monkeypatch):
    import threading
    import time

    import inferra.library as library_module

    data = tmp_path / "data"
    project = new_project_folder(data, "Plates", "20261206a")
    lib = library(tmp_path)
    real = library_module.write_project

    def slow(changed):  # both requests have read the project before either writes, unless a lock keeps them apart
        time.sleep(0.2)
        return real(changed)

    monkeypatch.setattr(library_module, "write_project", slow)
    threads = [threading.Thread(target=lib.add_set, args=(project.id, label, "marks", None))
               for label in ("First look", "Second look")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(s.label for s in read_v2(data / "Plates").internal.annotations) == ["First look", "Second look"]
