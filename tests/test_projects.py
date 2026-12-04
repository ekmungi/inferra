"""Project files: what project.json holds, how Inferra 0.1's projects move over, and adding files to a project."""

import json

import pytest
from PIL import Image

from conftest import write_model
from inferra.library import Library
from inferra.projects import (OPEN_FILE, PROJECT_FILE, Project, project_name, read_open, read_project, with_files,
                              write_open, write_project)

DETECTOR = "class Detector:\n    def detect(self, image):\n        return []\n"


def picture(path, size=(20, 10)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, "white").save(path)
    return path


def library(tmp_path):
    lib = Library(tmp_path / "data", tmp_path / "models", device="cpu")
    lib.migrate()
    return lib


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
        write_project(with_files(project, ["D:/x.png"]))
    assert (tmp_path / PROJECT_FILE).read_text() == "{not json"


def test_unusable_fields_are_dropped_when_read(tmp_path):
    (tmp_path / PROJECT_FILE).write_text(json.dumps({"name": "", "mpp": -1, "files": ["a", 3, "a", ""],
                                                     "models": ["Counter", "C:/models/x"], "layout": {"panes": 3}}))
    project = read_project(tmp_path)
    assert project.name == project_name(tmp_path.name)
    assert project.mpp is None and project.files == ("a",) and project.layout == {}
    assert project.models == ("counter", "C:/models/x")


def test_inferra_0_1_projects_move_over_without_losing_anything(tmp_path):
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
    listed = {p["id"]: p for p in lib.projects()}
    assert sorted(listed) == ["demo", "inflammation", "traffic"]
    assert listed["inflammation"]["models"] == ["nuclei", "anything"]
    assert listed["inflammation"]["layout"] == {"panes": 4, "line_up": ["marks", "nuclei"]}
    assert listed["inflammation"]["name"] == "Inflammation" and listed["inflammation"]["files"] == 1
    assert listed["demo"]["models"] == ["anything", "blob-finder"]  # the example model stays in the demonstration
    assert listed["traffic"]["files"] == 1 and read_project(data / "traffic").files == (str(elsewhere),)
    assert (data / "inflammation" / "layout.json").is_file() and (data / ".sources.json").is_file()  # nothing deleted
    before = (data / "inflammation" / PROJECT_FILE).read_text()
    assert library(tmp_path).projects() == lib.projects()  # a second start writes nothing new
    assert (data / "inflammation" / PROJECT_FILE).read_text() == before


def test_only_open_projects_are_listed(tmp_path):
    data = tmp_path / "data"
    picture(data / "kept" / "a.png")
    picture(data / "closed" / "b.png")
    write_open(data, [data / "kept"])
    lib = library(tmp_path)
    assert [p["id"] for p in lib.projects()] == ["kept"]
    assert [m.name for m in lib.media().values()] == ["a.png"]


def test_a_new_project_may_live_outside_the_data_folder(tmp_path):
    lib = library(tmp_path)
    elsewhere = tmp_path / "D-drive"
    assert lib.create_project("Plates", parent=elsewhere) == "Plates"
    picture(elsewhere / "Plates" / "well.png")
    lib.forget_scan()
    listed = {p["id"]: p for p in lib.projects()}
    assert listed["Plates"]["folder"] == str(elsewhere / "Plates") and listed["Plates"]["files"] == 1
    assert str((elsewhere / "Plates").resolve()) in {str(f) for f in read_open(tmp_path / "data")}
    with pytest.raises(FileExistsError):
        lib.create_project("plates")  # an open project has that name already


def test_files_and_folders_are_added_to_a_project_once_each(tmp_path):
    lib = library(tmp_path)
    lib.create_project("traffic")
    folder = tmp_path / "shots"
    picture(folder / "a.png")
    picture(folder / "sub" / "b.jpg")
    picture(folder / ".hidden" / "c.png")
    (folder / "notes.txt").write_text("not a picture")
    single = picture(tmp_path / "single.png")
    done = lib.add_files("traffic", [folder, single])
    assert done.added == 3 and done.refused == []
    assert sorted(m.name for m in lib.media("traffic").values()) == ["shots/a.png", "shots/sub/b.jpg", "single.png"]
    assert lib.add_files("traffic", [folder]).added == 0  # added before


def test_paths_that_cannot_be_added_are_refused_with_a_reason(tmp_path):
    lib = library(tmp_path)
    lib.create_project("demo")
    inside = picture(tmp_path / "data" / "demo" / "x.png")
    text = tmp_path / "notes.txt"
    text.write_text("no")
    done = lib.add_files("demo", [tmp_path / "missing", text, inside])
    assert done.added == 0 and len(done.refused) == 3
    assert "not found" in done.refused[0] and "not a picture" in done.refused[1] and "already" in done.refused[2]
    assert read_project(tmp_path / "data" / "demo").files == ()


def test_a_model_folder_kept_elsewhere_is_offered_by_its_project(tmp_path):
    lib = library(tmp_path)
    lib.create_project("plates")
    folder = write_model(tmp_path / "far" / "Counter", {"adapter": "detector.py:Detector"}, DETECTOR)
    lib.add_model_to("plates", folder)
    assert read_project(tmp_path / "data" / "plates").models == (str(folder.resolve()),)
    assert "counter" in {spec.id for spec in lib.models()}
    assert {p["id"]: p for p in lib.projects()}["plates"]["models"] == ["counter"]


def test_a_picture_without_its_own_resolution_takes_the_projects(tmp_path):
    lib = library(tmp_path)
    lib.create_project("cells")
    folder = tmp_path / "data" / "cells"
    write_project(Project(folder, "cells", mpp=0.5))
    picture(folder / "tile.png")
    lib.forget_scan()
    (media_id,) = lib.media("cells")
    assert lib.source(media_id).mpp == 0.5


def test_an_unreadable_open_list_opens_the_data_folders_projects(tmp_path):
    data = tmp_path / "data"
    picture(data / "kept" / "a.png")
    data.joinpath(OPEN_FILE).write_text("broken")
    assert [p["id"] for p in library(tmp_path).projects()] == ["kept"]


def test_a_folder_from_anywhere_opens_as_a_project_and_gets_a_project_file(tmp_path):
    lib = library(tmp_path)
    folder = tmp_path / "far" / "plates"
    picture(folder / "well.png")
    assert lib.open_project(folder) == "plates"
    assert (folder / PROJECT_FILE).is_file() and read_project(folder).name == "Plates"
    assert lib.open_project(folder) == "plates"  # opening it again only chooses it
    assert [m.name for m in lib.media("plates").values()] == ["well.png"]


def test_a_second_open_project_of_the_same_name_or_a_drive_is_refused(tmp_path):
    lib = library(tmp_path)
    picture(tmp_path / "one" / "plates" / "a.png")
    picture(tmp_path / "two" / "plates" / "b.png")
    lib.open_project(tmp_path / "one" / "plates")
    with pytest.raises(FileExistsError, match="open already"):
        lib.open_project(tmp_path / "two" / "plates")
    with pytest.raises(ValueError, match="whole drive"):
        lib.open_project(tmp_path.anchor)
    with pytest.raises(ValueError, match="not a folder"):
        lib.open_project(tmp_path / "missing")


def test_closing_a_project_keeps_its_files_and_forgets_its_media(tmp_path):
    lib = library(tmp_path)
    folder = tmp_path / "far" / "plates"
    picture(folder / "well.png")
    lib.open_project(folder)
    (media_id,) = lib.media("plates")
    lib.source(media_id)
    lib.close_project("plates")
    assert [p["id"] for p in lib.projects()] == [] and lib.media() == {}
    assert (folder / PROJECT_FILE).is_file() and (folder / "well.png").is_file()
    assert lib.open_project(folder) == "plates"  # and it opens again as it was
