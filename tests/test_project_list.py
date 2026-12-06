"""The list of projects: the folders in the data folder, the outside folders Inferra knows, and new or adopted folders."""

import json

import pytest

from conftest import small_picture, snapshot
from inferra.project_file import Entries, file_name, read_project
from inferra.project_list import (LIST_FILE, adopt_folder, data_folders, has_list, is_inside, known_codes,
                                  new_project_folder, read_outside, write_outside)


def test_the_list_holds_outside_folders_and_reads_the_old_open_list(tmp_path):
    data, far = tmp_path / "data", tmp_path / "far"
    data.mkdir()
    far.mkdir()
    assert not has_list(data) and read_outside(data) == []
    (data / ".projects.json").write_text(json.dumps({"open": [str(data / "demo"), str(far)]}), encoding="utf-8")
    assert has_list(data) and LIST_FILE == ".projects.json"
    assert read_outside(data) == [far.resolve()]
    write_outside(data, [far])
    assert json.loads((data / ".projects.json").read_text(encoding="utf-8")) == {"outside": [str(far.resolve())]}
    assert read_outside(data) == [far.resolve()]


def test_the_outside_list_keeps_each_folder_once_and_folders_that_are_not_there(tmp_path):
    data, far, gone = tmp_path / "data", tmp_path / "far", tmp_path / "unplugged" / "plates"
    far.mkdir()
    write_outside(data, [far, gone, far, data / "inside"])
    assert read_outside(data) == [far.resolve(), gone.resolve()]
    assert not list(data.glob("*.part"))


@pytest.mark.parametrize("text", ["{not json", "[1, 2]", '{"outside": "D:/plates"}', '{"outside": [3, ""]}'])
def test_an_unreadable_list_reads_as_empty(tmp_path, text):
    (tmp_path / ".projects.json").write_text(text, encoding="utf-8")
    assert read_outside(tmp_path) == []


def test_data_folders_are_every_folder_not_hidden(tmp_path):
    for name in ["b-project", "A project", ".hidden"]:
        (tmp_path / name).mkdir()
    (tmp_path / "loose.txt").write_text("x", encoding="utf-8")
    assert [p.name for p in data_folders(tmp_path)] == ["A project", "b-project"]
    assert data_folders(tmp_path / "missing") == []
    assert is_inside(tmp_path, tmp_path / "b-project") and not is_inside(tmp_path / "b-project", tmp_path)


def test_a_new_project_folder_has_images_annotations_and_one_project_file(tmp_path):
    project = new_project_folder(tmp_path, "Plates", "20261206a", note=" plates ", mpp=4.5, models=("counter",))
    assert sorted(p.name for p in (tmp_path / "Plates").iterdir()) == ["annotations", "images", "project_inferra_20261206a.json"]
    assert project.internal.images == ("images/",) and project.external == Entries()
    assert (project.id, project.name, project.note, project.mpp, project.models) == ("20261206a", "Plates", "plates", 4.5,
                                                                                      ("counter",))
    assert read_project(tmp_path / "Plates") == project


def test_a_new_project_is_made_in_a_parent_that_does_not_exist_yet(tmp_path):
    project = new_project_folder(tmp_path / "new" / "parent", "Plates", "20261206a")
    assert (project.folder / file_name("20261206a")).is_file()


def test_a_new_project_refuses_a_folder_that_exists_in_any_capitals(tmp_path):
    (tmp_path / "PLATES").mkdir()
    before = snapshot(tmp_path)
    with pytest.raises(FileExistsError, match="exists already"):
        new_project_folder(tmp_path, "plates", "20261206a")
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize("name", ["", "a/b", "..", "CON"])
def test_a_new_project_refuses_a_name_that_cannot_be_a_folder(tmp_path, name):
    with pytest.raises(ValueError):
        new_project_folder(tmp_path, name, "20261206a")
    assert list(tmp_path.iterdir()) == []


def test_adopting_a_folder_lists_all_of_it_and_moves_nothing(tmp_path):
    folder = tmp_path / "Shots of plates"
    small_picture(folder / "a.png")
    small_picture(folder / "sub" / "b.png")
    (folder / "notes.txt").write_text("notes", encoding="utf-8")
    before = snapshot(folder)
    project = adopt_folder(folder, "20261206a")
    after = snapshot(folder)
    after.pop("project_inferra_20261206a.json")
    assert after == before and project.internal.images == ("./",)
    assert project.name == "Shots of plates" and read_project(folder) == project


def test_a_folder_that_holds_a_project_file_is_not_adopted(tmp_path):
    new_project_folder(tmp_path, "Plates", "20261206a")
    (tmp_path / "Old").mkdir()
    (tmp_path / "Old" / "project.json").write_text("{}", encoding="utf-8")
    for folder in [tmp_path / "Plates", tmp_path / "Old"]:
        before = snapshot(folder)
        with pytest.raises(FileExistsError):
            adopt_folder(folder, "20261206b")
        assert snapshot(folder) == before


def test_known_codes_come_from_the_file_names(tmp_path):
    new_project_folder(tmp_path, "Plates", "20261206a")
    new_project_folder(tmp_path, "Wells", "20261206b")
    (tmp_path / "Wells" / file_name("20261207c")).write_text("{not json", encoding="utf-8")
    (tmp_path / "Plain").mkdir()
    assert known_codes(data_folders(tmp_path)) == {"20261206a", "20261206b", "20261207c"}
    assert known_codes([tmp_path / "missing"]) == set()
