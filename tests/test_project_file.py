"""The format 2 project file: its dated code, its internal and external sections, and how it is read and written."""

import json
import string
from datetime import date

import pytest

from inferra.project_file import (Entries, Problem, Project, SetEntry, as_entry, code_of, fallback_id, file_name,
                                  internal_path, is_code, new_code, project_files, read_project, shown_with_error,
                                  with_entries, with_set, write_project)
from handover_kit import write_handover_project
from inferra.handover_record import EXPORT_ID, Handover, is_model_id, read_record
from inferra.projects import project_name


def write_raw(folder, code, raw):
    """Write a project file holding raw (a dict, or text as it is) and return its path."""
    path = folder / file_name(code)
    path.write_text(raw if isinstance(raw, str) else json.dumps(raw), encoding="utf-8")
    return path


def test_codes_take_the_first_free_letter_of_the_day():
    day = date(2026, 12, 6)
    assert new_code(day, []) == "20261206a"
    assert new_code(day, ["20261206a", "20261205a"]) == "20261206b"
    assert new_code(day, ["20261206a", "20261206c"]) == "20261206b"
    with pytest.raises(ValueError, match="26 projects"):
        new_code(day, [f"20261206{c}" for c in string.ascii_lowercase])


def test_a_code_is_eight_digits_and_one_lowercase_letter():
    assert is_code("20261206a") and is_code("20261206z")
    assert not any(is_code(text) for text in ["20261206", "20261206A", "2026126a", "20261206ab", "folder-0123456789ab"])
    assert file_name("20261206a") == "project_inferra_20261206a.json"


def test_a_project_file_round_trips_under_its_code(tmp_path):
    project = Project(tmp_path, "20261206a", "Viral plaques",
                      internal=Entries(images=("images/",),
                                       annotations=(SetEntry("annotations/human/", "Human annotations", classes=("plaque",)),)),
                      external=Entries(images=("D:/plates/",)), models=("plaque-counter",), layout={"panes": 1})
    path = write_project(project)
    assert path.name == "project_inferra_20261206a.json" and read_project(tmp_path) == project
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["format"] == 2 and raw["id"] == "20261206a"
    assert raw["internal"]["annotations"][0] == {"path": "annotations/human/", "label": "Human annotations", "format": "marks",
                                                 "shape": "points", "classes": ["plaque"], "made_from": None}
    assert not list(tmp_path.glob("*.part"))


def test_a_set_made_from_several_files_keeps_them_all(tmp_path):
    entry = SetEntry("annotations/coco/", "COCO set", format="coco", shape="mixed", made_from=("D:/a.json", "D:/b.json"))
    project = Project(tmp_path, "20261206a", "Plates", internal=Entries(annotations=(entry,)))
    write_project(project)
    assert read_project(tmp_path).internal.annotations == (entry,)


def test_both_sections_and_every_list_are_optional(tmp_path):
    write_raw(tmp_path, "20261206a", {"format": 2, "id": "20261206a", "name": "X"})
    project = read_project(tmp_path)
    assert project.internal == Entries() and project.external == Entries() and project.error == ""
    write_raw(tmp_path, "20261206a", {"format": 2, "name": "X", "internal": {"images": ["images/"]}, "external": {}})
    project = read_project(tmp_path)
    assert project.internal == Entries(images=("images/",)) and project.external == Entries()


def test_a_folder_without_a_project_file_is_not_a_project(tmp_path):
    with pytest.raises(FileNotFoundError):
        read_project(tmp_path)
    assert project_files(tmp_path) == [] and project_files(tmp_path / "missing") == []


def test_internal_paths_stay_in_the_folder(tmp_path):
    assert internal_path(tmp_path, "images") == internal_path(tmp_path, "images/") == internal_path(tmp_path, "images\\") \
        == tmp_path / "images"
    assert internal_path(tmp_path, "./") == tmp_path
    assert internal_path(tmp_path, "images/sub/a.png") == tmp_path / "images" / "sub" / "a.png"


@pytest.mark.parametrize("entry", ["../outside/", "C:/elsewhere", "/rooted", "images/../x", "\\\\server\\share"])
def test_an_internal_path_that_leaves_the_folder_is_refused(tmp_path, entry):
    with pytest.raises(ValueError, match="leaves the project folder"):
        internal_path(tmp_path, entry)


def test_entries_are_written_with_forward_slashes_and_folders_end_with_one():
    assert as_entry("images", is_folder=True) == "images/"
    assert as_entry("images\\sub\\", is_folder=True) == "images/sub/"
    assert as_entry(".", is_folder=True) == "./"
    assert as_entry("D:\\plates\\a.png", is_folder=False) == "D:/plates/a.png"


def test_two_project_files_are_shown_with_an_error_naming_both_and_neither_is_written(tmp_path):
    first = write_raw(tmp_path, "20261206a", {"format": 2, "name": "One"})
    second = write_raw(tmp_path, "20261207a", {"format": 2, "name": "Two"})
    texts = (first.read_text(encoding="utf-8"), second.read_text(encoding="utf-8"))
    project = read_project(tmp_path)
    assert first.name in project.error and second.name in project.error
    assert project.id == fallback_id(tmp_path)
    with pytest.raises(ValueError):
        write_project(project)
    with pytest.raises(ValueError):
        write_project(Project(tmp_path, "20261206a", "One"))
    assert (first.read_text(encoding="utf-8"), second.read_text(encoding="utf-8")) == texts


@pytest.mark.parametrize("text", ["{not json", '{"format": 3, "id": "20261206a", "name": "X"}', "[1, 2]"])
def test_an_unreadable_or_newer_project_file_is_shown_with_its_reason_and_never_overwritten(tmp_path, text):
    path = write_raw(tmp_path, "20261206a", text)
    project = read_project(tmp_path)
    assert project.error and project.id == fallback_id(tmp_path) and not is_code(project.id)
    with pytest.raises(ValueError):
        write_project(project)
    assert path.read_text(encoding="utf-8") == text


def test_a_newer_project_file_says_so(tmp_path):
    write_raw(tmp_path, "20261206a", {"format": 5, "name": "X"})
    assert "newer" in read_project(tmp_path).error


def test_a_project_shown_with_an_error_is_named_after_its_folder(tmp_path):
    folder = tmp_path / "car-tracking"
    project = shown_with_error(folder, "Something is wrong.")
    assert (project.name, project.error, project.id) == ("Car tracking", "Something is wrong.", fallback_id(folder))
    assert fallback_id(folder).startswith("folder-") and len(fallback_id(folder)) == len("folder-") + 12
    assert fallback_id(folder) != fallback_id(tmp_path)


def test_the_code_in_the_file_name_is_the_projects_id(tmp_path):
    write_raw(tmp_path, "20261206a", {"format": 2, "id": "20261207b", "name": "X"})
    assert read_project(tmp_path).id == "20261206a"
    assert code_of(tmp_path / "project_inferra_20261206a.json") == "20261206a"
    assert code_of(tmp_path / "project_inferra_copy.json") is None and code_of(tmp_path / "project.json") is None


def test_a_file_name_without_a_code_is_shown_with_an_error(tmp_path):
    (tmp_path / "project_inferra_copy.json").write_text(json.dumps({"format": 2, "name": "X"}), encoding="utf-8")
    project = read_project(tmp_path)
    assert "project_inferra_copy.json" in project.error and project.id == fallback_id(tmp_path)


def test_unusable_fields_read_as_their_defaults(tmp_path):
    write_raw(tmp_path, "20261206a", {
        "format": 2, "name": "  ", "note": 5, "mpp": -1, "models": ["Counter", 3, "", "Counter"], "layout": {"panes": 3},
        "internal": {"images": ["images/", "images/", 7, " "], "other": "notes",
                     "annotations": [{"path": "annotations/a/"}, {"path": "annotations/b/", "label": "B", "shape": "stars",
                                                                 "format": "pdf", "classes": ["x", 2, "x"], "made_from": 4},
                                     "junk", {"label": "No path"}]},
        "external": ["D:/plates"]})
    project = read_project(tmp_path)
    assert project.name == project_name(tmp_path.name) and project.note == ""
    assert project.mpp is None and project.models == ("counter",) and project.layout == {}
    assert project.internal.images == ("images/",) and project.internal.other == ()
    assert project.internal.annotations == (SetEntry("annotations/b/", "B", "marks", "points", ("x",), None),)
    assert project.external == Entries()


def test_problems_say_where_and_only_problems_that_are_not_missing_items_carry_a_message():
    assert Problem("external", "images", "D:/plates").to_json() == {"section": "external", "kind": "images", "path": "D:/plates"}
    assert Problem("project", "problem", "", "Two project files.").to_json()["message"] == "Two project files."


def test_a_set_is_added_once_and_replaced_by_its_path(tmp_path):
    project = Project(tmp_path, "20261206a", "Plates")
    first = SetEntry("annotations/human/", "Human annotations")
    added = with_set(project, first)
    assert added.internal.annotations == (first,) and project.internal.annotations == ()
    updated = SetEntry("annotations/human", "Human annotations", classes=("plaque",))
    assert with_set(added, updated).internal.annotations == (updated,)
    other = SetEntry("annotations/second/", "Second")
    assert with_set(added, other).internal.annotations == (first, other)


def test_images_entries_are_added_to_their_section_once(tmp_path):
    project = Project(tmp_path, "20261206a", "Plates", internal=Entries(images=("images/",)))
    grown = with_entries(project, "external", ["D:/plates/", "D:/plates/", "E:/a.png"])
    assert grown.external.images == ("D:/plates/", "E:/a.png") and grown.internal.images == ("images/",)
    assert with_entries(grown, "internal", ["images/", "sub/"]).internal.images == ("images/", "sub/")
    with pytest.raises(ValueError):
        with_entries(project, "elsewhere", ["x"])


# ---- Format 3: the hand-over record ----------------------------------------------------------------------


def a_record(tmp_path):
    """A hand-over record as the project command writes it, with one picture and one model."""
    return Handover(str(tmp_path / "h"), "plates-k3x9q2", "a" * 64,
                    images=(str(tmp_path / "h" / "images" / "p1.png"),),
                    annotations=str(tmp_path / "h" / "ground-truth") + "/",
                    models=(("unet", str(tmp_path / "models" / "unet")),), unchecked=("unet",))


def test_a_project_with_a_handover_record_is_format_3_and_reads_back(tmp_path):
    record = a_record(tmp_path)
    folder = write_handover_project(tmp_path / "p", "20261209a", record)
    raw = json.loads((folder / file_name("20261209a")).read_text("utf-8"))
    assert raw["format"] == 3 and raw["handover"]["models"] == [{"id": "unet", "folder": record.models[0][1]}]
    assert read_project(folder).handover == record


def test_a_project_without_a_record_stays_format_2(tmp_path):
    write_project(Project(tmp_path, "20261209a", "Plates"))
    raw = json.loads((tmp_path / file_name("20261209a")).read_text("utf-8"))
    assert raw["format"] == 2 and "handover" not in raw
    assert read_project(tmp_path).handover is None


def test_a_format_5_file_is_refused_as_written_by_a_newer_inferra(tmp_path):
    write_raw(tmp_path, "20261209a", {"format": 5, "id": "20261209a", "name": "X",
                                      "handover": a_record(tmp_path).to_json()})
    assert "newer Inferra (format 5)" in read_project(tmp_path).error


def test_a_format_4_file_holds_a_set_with_outputs_and_a_models_stored_answers(tmp_path):
    """Format 4 is written only for a project with such a set, and reads back with the set as it was."""
    from inferra.outputs import LABEL, Output
    grade = Output("grade", LABEL, ("1", "2", "3"))
    sets = (SetEntry("G:/export/ground-truth/", "Reference standard", outputs=(grade,)),
            SetEntry("G:/export/answers/unet/", "unet (stored answers)", outputs=(grade,), answers_of="unet"))
    written = write_project(Project(tmp_path, "20261213a", "Grades", external=Entries(annotations=sets)))
    raw = json.loads(written.read_text(encoding="utf-8"))
    assert raw["format"] == 4 and raw["external"]["annotations"][1]["answers_of"] == "unet"
    assert read_project(tmp_path).external.annotations == sets


def test_a_project_without_such_a_set_is_written_as_before(tmp_path):
    written = write_project(Project(tmp_path, "20261213a", "Plain", internal=Entries(
        annotations=(SetEntry("annotations/mine/", "Mine"),))))
    raw = json.loads(written.read_text(encoding="utf-8"))
    assert raw["format"] == 2
    assert set(raw["internal"]["annotations"][0]) == {"path", "label", "format", "shape", "classes", "made_from"}


def test_a_format_3_file_without_a_record_is_shown_with_an_error(tmp_path):
    path = write_raw(tmp_path, "20261209a", {"format": 3, "id": "20261209a", "name": "X"})
    project = read_project(tmp_path)
    assert "hand-over record" in project.error and not is_code(project.id)
    with pytest.raises(ValueError):
        write_project(project)
    assert json.loads(path.read_text("utf-8"))["format"] == 3


@pytest.mark.parametrize("damage", [[], {"export_id": "Plates"}, {"revision": "abc"},
                                    {"models": [{"id": "marks", "folder": "x"}]}])
def test_a_format_3_file_with_a_damaged_record_is_shown_with_an_error(tmp_path, damage):
    record = damage if isinstance(damage, list) else {**a_record(tmp_path).to_json(), **damage}
    write_raw(tmp_path, "20261209a", {"format": 3, "id": "20261209a", "name": "X", "handover": record})
    project = read_project(tmp_path)
    assert "hand-over record" in project.error and project.handover is None


def test_a_format_2_file_with_a_handover_key_reads_without_a_record(tmp_path):
    write_raw(tmp_path, "20261209a", {"format": 2, "id": "20261209a", "name": "X",
                                      "handover": a_record(tmp_path).to_json()})
    project = read_project(tmp_path)
    assert project.error == "" and project.handover is None


def test_a_record_with_a_relative_folder_or_a_bad_list_is_refused(tmp_path):
    good = a_record(tmp_path).to_json()
    assert read_record(good) == a_record(tmp_path)
    for damage in ({"folder": "h"}, {"folder": ""}, {"images": "p1.png"}, {"images": [3]},
                   {"unchecked": ["Unet"]}, {"left_out": "unet"}, {"models": [{"id": "unet"}]},
                   {"annotations": 4}, {"images": ["x"] * 501}):
        with pytest.raises(ValueError):
            read_record({**good, **damage})


def test_model_ids_follow_the_contract():
    assert is_model_id("unet") and is_model_id("plaque-finder.v2_1") and is_model_id("a" * 80)
    for bad in ("marks", "Unet", "-unet", "a" * 81, "", "un et", 3):
        assert not is_model_id(bad)
    assert EXPORT_ID.fullmatch("plaque-study-plates-k3x9q2") and not EXPORT_ID.fullmatch("Plates")
