"""The problems the status bar lists: missing entries and models, annotation files whose picture is gone, marks
files outside any set, two files with one name, and a project file that cannot be read."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import small_picture, write_model
from inferra.annotation_sets import index_set, shown_sets
from inferra.project_checks import (annotation_problems, duplicate_names, file_problems, leftover_marks,
                                    model_problems)
from inferra.project_file import Entries, Problem, Project, SetEntry, read_project
from inferra.project_media import list_media
from inferra.sources import MediaInfo

CODE = "20261206a"
HUMAN = SetEntry("annotations/human/", "Human annotations")


def set_file(folder, name, picture, marks=((1, 2),)):
    """A set file naming its picture."""
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"picture": picture, "note": "", "distance": 10,
            "marks": [{"x": x, "y": y, "cls": "plaque"} for x, y in marks]}
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def human_project(folder, external=Entries()):
    """A project with images/ and the human set, both inside its folder."""
    return Project(folder, CODE, "Plates", internal=Entries(images=("images/",), annotations=(HUMAN,)),
                   external=external)


def test_an_annotation_file_whose_picture_is_gone_is_reported_and_kept(tmp_path):
    folder = tmp_path / "plates"
    small_picture(folder / "images" / "a.png")
    set_file(folder / "annotations" / "human", "a.marks.json", "images/a.png")
    set_file(folder / "annotations" / "human", "gone.marks.json", "images/gone.png")
    project = human_project(folder)
    index = index_set(project, "internal", HUMAN, {})
    (problem,) = annotation_problems(project, [index], names={"images/a.png"})
    assert (problem.section, problem.kind) == ("internal", "annotations")
    assert problem.path == str(folder / "annotations" / "human")
    assert "images/gone.png" in problem.message and "kept" in problem.message
    assert (folder / "annotations" / "human" / "gone.marks.json").is_file()
    assert annotation_problems(project, [index], names={"images/a.png", "images/gone.png"}) == []  # the picture is back


def test_many_files_without_their_picture_make_one_problem_with_a_few_examples(tmp_path):
    folder = tmp_path / "plates"
    (folder / "images").mkdir(parents=True)  # present, so its pictures are not under a missing entry
    for n in range(5):
        set_file(folder / "annotations" / "human", f"p{n}.marks.json", f"images/p{n}.png")
    project = human_project(folder)
    (problem,) = annotation_problems(project, [index_set(project, "internal", HUMAN, {})], names=set())
    assert problem.message.startswith("5 annotation files") and "images/p0.png" in problem.message
    assert "and 2 more" in problem.message and "images/p4.png" not in problem.message


def test_annotations_of_pictures_on_a_missing_drive_are_not_reported_twice(tmp_path):
    folder = tmp_path / "plates"
    unplugged = tmp_path / "E-drive" / "plates"  # never made: the drive is not plugged in
    single = tmp_path / "E-drive" / "single.png"
    small_picture(folder / "images" / "a.png")
    set_file(folder / "annotations" / "human", "a.marks.json", "plates/a.png")
    set_file(folder / "annotations" / "human", "single.marks.json", "single.png")
    project = human_project(folder, external=Entries(images=(str(unplugged), str(single))))
    index = index_set(project, "internal", HUMAN, {})
    problems = file_problems(project, list_media(project), [index])
    assert problems == [Problem("external", "images", str(unplugged)), Problem("external", "images", str(single))]


def test_a_missing_model_is_reported_where_inferra_looked(tmp_path):
    elsewhere = tmp_path / "experiments" / "exp-004"
    present = write_model(tmp_path / "experiments" / "exp-005", {"name": "Exp 5"})
    project = Project(tmp_path, CODE, "Plates", models=("blob-finder", "plaque-counter", str(elsewhere), str(present)))
    missing_path = Problem("models", "model", str(elsewhere))
    assert model_problems(project, {"blob-finder"}, tmp_path / "models") == [
        Problem("models", "model", str(tmp_path / "models" / "plaque-counter")), missing_path]
    assert model_problems(project, {"blob-finder", "plaque-counter"}, None) == [missing_path]
    assert model_problems(project, {"blob-finder"}, None)[0] == Problem("models", "model", "plaque-counter")


def test_marks_files_left_by_the_move_are_reported(tmp_path):
    folder = tmp_path / "plates"
    small_picture(folder / "images" / "a.png")
    project = human_project(folder)
    assert leftover_marks(project) == []
    set_file(folder, "lost.marks.json", "")
    set_file(folder / "marks", "ghost-0123456789ab.marks.json", "")
    set_file(folder / "marks", "other-0123456789ab.marks.json", "")
    top, marks = leftover_marks(project)
    assert (top.section, top.kind, top.path) == ("internal", "annotations", str(folder))
    assert "lost.marks.json" in top.message and "not shown" in top.message
    assert marks.path == str(folder / "marks") and marks.message.startswith("2 annotation files")


def test_marks_files_in_a_set_kept_in_the_project_folder_itself_are_not_leftovers(tmp_path):
    folder = tmp_path / "plates"
    set_file(folder, "a.marks.json", "a.png")
    whole = SetEntry("./", "Old marks")
    project = Project(folder, CODE, "Plates", internal=Entries(images=("./",), annotations=(whole,)))
    assert leftover_marks(project) == []


def test_an_unreadable_project_file_is_a_problem_with_its_message(tmp_path):
    folder = tmp_path / "plates"
    folder.mkdir()
    (folder / f"project_inferra_{CODE}.json").write_text("{not json", encoding="utf-8")
    set_file(folder, "a.marks.json", "a.png")
    project = read_project(folder)
    assert project.error
    assert file_problems(project, [], []) == [Problem("project", "problem", str(folder), project.error)]


def test_two_files_with_one_name_are_reported(tmp_path):
    folder, far = tmp_path / "plates", tmp_path / "far" / "images"
    small_picture(folder / "images" / "a.png")
    small_picture(far / "a.png")
    small_picture(far / "b.png")
    project = Project(folder, CODE, "Plates", internal=Entries(images=("images/",)),
                      external=Entries(images=(str(far),)))
    media = list_media(project)
    assert [m.name for m in media] == ["images/a.png", "images/a.png", "images/b.png"]
    (problem,) = duplicate_names(media)
    assert (problem.section, problem.kind) == ("project", "problem")
    assert str(folder / "images" / "a.png") in problem.message and str(far / "a.png") in problem.message


def test_names_that_differ_only_in_unicode_form_are_one_name(tmp_path):
    composed, decomposed = "images/\u00fc.png", "images/u\u0308.png"
    media = [MediaInfo("a" * 12, composed, tmp_path / "1.png", CODE, "picture"),
             MediaInfo("b" * 12, decomposed, tmp_path / "2.png", CODE, "picture")]
    assert len(duplicate_names(media)) == 1


def test_file_problems_come_in_the_order_the_status_bar_lists_them(tmp_path):
    folder, far = tmp_path / "plates", tmp_path / "far" / "images"
    small_picture(folder / "images" / "a.png")
    small_picture(far / "a.png")
    set_file(folder / "annotations" / "human", "a.marks.json", "images/a.png")
    set_file(folder / "annotations" / "human", "gone.marks.json", "images/gone.png")
    (folder / "annotations" / "human" / "nameless.marks.json").write_text('{"marks": []}', encoding="utf-8")
    set_file(folder, "lost.marks.json", "")
    project = Project(folder, CODE, "Plates", internal=Entries(images=("images/", "notes/"), annotations=(HUMAN,)),
                      external=Entries(images=(str(far),)))
    index = index_set(project, "internal", HUMAN, {})
    problems = file_problems(project, list_media(project), [index])
    assert [(p.section, p.path) for p in problems] == [
        ("internal", str(folder / "notes")),                       # a missing entry
        ("internal", str(folder / "annotations" / "human")),       # a file that names no picture
        ("internal", str(folder / "annotations" / "human")),       # a file whose picture is gone
        ("internal", str(folder)),                                 # marks outside any set
        ("project", str(far / "a.png"))]                           # two files named images/a.png


def test_problems_read_as_the_status_bar_expects():
    assert Problem("external", "images", "D:/plates").to_json() == {"section": "external", "kind": "images",
                                                                    "path": "D:/plates"}
    assert Problem("project", "problem", "", "Two project files.").to_json()["message"] == "Two project files."


def test_a_project_without_problems_has_none(tmp_path):
    folder = tmp_path / "plates"
    small_picture(folder / "images" / "a.png")
    set_file(folder / "annotations" / "human", "a.marks.json", "images/a.png")
    project = human_project(folder)
    assert file_problems(project, list_media(project), [index_set(project, "internal", HUMAN, {})]) == []
    assert model_problems(project, set(), Path(tmp_path / "models")) == []


def external_project(folder, entry, internal=()):
    """A project with one external set, and the internal sets given."""
    return Project(folder, CODE, "Plates", internal=Entries(annotations=tuple(internal)),
                   external=Entries(annotations=(entry,)))


def problems_of(project):
    """The project's file problems, with its sets read as the project list reads them."""
    sets = [index_set(project, section, entry, {}) for section, entry in shown_sets(project)]
    return file_problems(project, list_media(project), sets)


@pytest.mark.parametrize("form", ["coco", "csv", "geojson", "masks"])
def test_an_external_set_in_another_tools_format_is_reported(tmp_path, form):
    original = tmp_path / "exports" / "plates.json"
    original.parent.mkdir()
    original.write_text("{}", encoding="utf-8")
    (problem,) = problems_of(external_project(tmp_path / "plates", SetEntry(str(original), "Plaques", format=form)))
    assert (problem.section, problem.kind, problem.path) == ("external", "annotations", str(original))
    assert f'"{form}"' in problem.message and "Project settings" in problem.message and '"Plaques"' in problem.message


def test_an_external_original_of_an_imported_set_is_not_reported(tmp_path):
    original = tmp_path / "exports" / "plates.json"
    original.parent.mkdir()
    original.write_text("{}", encoding="utf-8")
    (tmp_path / "plates" / "annotations" / "human").mkdir(parents=True)
    same_label = SetEntry(str(original), "human ANNOTATIONS", format="coco")
    assert problems_of(external_project(tmp_path / "plates", same_label, [HUMAN])) == []
    imported = replace(HUMAN, made_from=(original.as_posix(),))
    for path in (str(original), str(original.parent) + "/"):  # the file itself, or the folder that holds it
        other_label = SetEntry(path, "Exports", format="coco")
        assert problems_of(external_project(tmp_path / "plates", other_label, [imported])) == []


def test_an_original_is_found_however_its_path_is_written(tmp_path):
    original = tmp_path / "exports" / "plates.json"
    original.parent.mkdir()
    original.write_text("{}", encoding="utf-8")
    (tmp_path / "plates" / "annotations" / "human").mkdir(parents=True)
    exports = original.parent.as_posix()
    imported = replace(HUMAN, made_from=("D:/other.json", str(original)))  # not the first file, nor the first set
    first = SetEntry("annotations/human/", "First reader")
    for written in (f"{exports}//plates.json", f"{exports}/./plates.json", f"{exports}/../exports/plates.json"):
        entry = SetEntry(written, "Exports", format="coco")
        assert problems_of(external_project(tmp_path / "plates", entry, [first, imported])) == []
    entry = SetEntry(str(original), "Exports", format="coco")
    by_folder = replace(HUMAN, made_from=str(original.parent))  # the whole folder was imported
    assert problems_of(external_project(tmp_path / "plates", entry, [by_folder])) == []


def test_a_folder_whose_name_begins_like_the_originals_is_another_folder(tmp_path):
    (tmp_path / "plates" / "annotations" / "human").mkdir(parents=True)
    imported = replace(HUMAN, made_from=str(tmp_path / "exports" / "plates.json"))
    by_folder = replace(HUMAN, made_from=str(tmp_path / "exports"))
    for name, internal in (("exp", imported), ("exports-2", by_folder), ("exports-2", HUMAN)):
        other = tmp_path / name
        other.mkdir(exist_ok=True)
        entry = SetEntry(str(other), "Exports", format="coco")
        (problem,) = problems_of(external_project(tmp_path / "plates", entry, [internal]))
        assert problem.path == str(other)


def test_an_external_set_that_is_shown_is_not_reported(tmp_path):
    small_picture(tmp_path / "far" / "a.png")
    set_file(tmp_path / "marks", "a.marks.json", "far/a.png")
    entry = SetEntry(str(tmp_path / "marks"), "Plaques")
    project = Project(tmp_path / "plates", CODE, "Plates",
                      external=Entries(images=(str(tmp_path / "far"),), annotations=(entry,)))
    assert problems_of(project) == []


def test_an_external_set_the_disk_refuses_to_list_is_reported(tmp_path):
    set_file(tmp_path / "marks", "a.marks.json", "far/a.png")
    project = external_project(tmp_path / "plates", SetEntry(str(tmp_path / "marks"), "Plaques"))
    (problem,) = file_problems(project, [], [])  # the project list leaves such a set out of the sets it read
    assert problem.path == str(tmp_path / "marks") and "found no folder" in problem.message


def test_an_external_set_without_marks_files_is_reported(tmp_path):
    folder = tmp_path / "exports"
    folder.mkdir()
    original = folder / "plates.json"
    original.write_text("{}", encoding="utf-8")
    for path in (folder, original):  # such as a set whose format Inferra does not know, which it reads as "marks"
        (problem,) = problems_of(external_project(tmp_path / "plates", SetEntry(str(path), "Plaques")))
        assert (problem.section, problem.kind, problem.path) == ("external", "annotations", str(path))
        assert ".marks.json" in problem.message and '"Plaques"' in problem.message


def test_an_external_set_is_reported_once(tmp_path):
    missing = tmp_path / "E-drive" / "plates.json"  # never made: the drive is not plugged in
    for form in ("coco", "marks"):
        project = external_project(tmp_path / "plates", SetEntry(str(missing), "Plaques", format=form))
        assert problems_of(project) == [Problem("external", "annotations", str(missing))]
        refused = SetEntry("plates.json", "Plaques", format=form)  # not a full path
        assert len(problems_of(external_project(tmp_path / "plates", refused))) == 1
    nameless = tmp_path / "nameless"
    nameless.mkdir()
    (nameless / "a.marks.json").write_text('{"marks": []}', encoding="utf-8")
    (problem,) = problems_of(external_project(tmp_path / "plates", SetEntry(str(nameless), "Plaques")))
    assert "does not say which picture" in problem.message


def test_a_new_internal_set_without_files_is_not_reported(tmp_path):
    (tmp_path / "plates" / "annotations" / "human").mkdir(parents=True)
    assert problems_of(Project(tmp_path / "plates", CODE, "Plates", internal=Entries(annotations=(HUMAN,)))) == []


def test_an_external_set_of_unknown_format_is_not_reported_once_it_is_imported(tmp_path):
    original = tmp_path / "plates.json"
    original.write_text("{}", encoding="utf-8")
    (tmp_path / "plates" / "annotations" / "human").mkdir(parents=True)
    imported = replace(HUMAN, made_from=str(original))
    assert problems_of(external_project(tmp_path / "plates", SetEntry(str(original), "Exports"), [imported])) == []
