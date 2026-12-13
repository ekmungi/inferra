"""Annotation sets: one folder per set, one file per picture, and each file found by the picture it names."""

import json
import unicodedata

import pytest

from inferra import annotation_sets
from inferra.annotation_sets import (DEFAULT_LABEL, LABEL_MAX, check_label, find_set, free_file_name, index_set,
                                     new_set, read_document, set_id, set_slug, shown_sets, write_document)
from inferra.project_file import Entries, Project, SetEntry

CODE = "20261206a"
HUMAN = SetEntry("annotations/human/", DEFAULT_LABEL)


def doc(n):
    """One picture's annotations, told apart by n."""
    return {"note": f"note {n}", "distance": 10.0, "marks": [{"x": float(n), "y": float(n), "cls": "plaque"}]}


def human_set(tmp_path):
    """A project with an empty internal human set, and the set's index."""
    project = Project(tmp_path, CODE, "Plates", internal=Entries(images=("images/",), annotations=(HUMAN,)))
    (tmp_path / "annotations" / "human").mkdir(parents=True)
    return project, index_set(project, "internal", HUMAN, {})


def fresh(index):
    """The set indexed again, after files were written."""
    project = Project(index.folder.parent.parent, CODE, "Plates", internal=Entries(annotations=(index.entry,)))
    return index_set(project, index.section, index.entry, {})


def set_file(folder, name, raw):
    """Write a set file holding raw as JSON."""
    path = folder / name
    path.write_text(json.dumps(raw), encoding="utf-8")
    return path


def test_a_set_folder_is_named_from_its_label_and_made_unique():
    assert set_slug("Human annotations", []) == "human-annotations"
    assert set_slug("Human annotations", ["Human-Annotations"]) == "human-annotations-2"
    assert set_slug("Human annotations", ["human-annotations", "human-annotations-2"]) == "human-annotations-3"
    assert set_slug("VACV/Plaque?", []) == "vacv-plaque" and set_slug("CON", []) == "con-set"
    assert set_slug("  ...  ", []) == "set" and set_slug("Nuclei (DAPI)", []) == "nuclei-dapi"


def test_file_names_are_made_unique_whatever_their_capitals():
    assert free_file_name("a", []) == "a.marks.json"
    assert free_file_name("a", ["A.marks.json"]) == "a-2.marks.json"
    assert free_file_name("a", ["a.marks.json", "a-2.MARKS.json"]) == "a-3.marks.json"


def test_two_pictures_with_one_stem_get_their_own_files_and_are_found_by_their_picture_field(tmp_path):
    project, index = human_set(tmp_path)
    folder = index.folder
    first = write_document(index, "images/a.png", doc(1))
    second = write_document(fresh(index), "plates/a.png", doc(2))
    assert (first.name, second.name) == ("a.marks.json", "a-2.marks.json")
    write_document(fresh(index), "plates/a.png", doc(3))  # replaces a-2 only
    assert read_document(first)["marks"] == doc(1)["marks"] and read_document(second)["marks"] == doc(3)["marks"]
    write_document(fresh(index), "images/A.png", doc(4))  # Windows sees A and a as one name
    assert len({p.name.lower() for p in folder.iterdir()}) == 3
    again = fresh(index)
    assert again.file_for("images/a.png") == first and again.file_for("plates/a.png") == second
    assert read_document(again.file_for("images/A.png"))["marks"] == doc(4)["marks"]
    assert again.file_for("images/b.png") is None and again.problems == ()


def test_a_picture_is_found_by_its_field_not_its_file_name(tmp_path):
    project, index = human_set(tmp_path)
    path = set_file(index.folder, "zzz.marks.json", {"picture": "images/a.png", **doc(1)})
    index = fresh(index)
    assert index.file_for("images/a.png") == path and index.file_for("images/zzz.png") is None
    assert write_document(index, "images/a.png", doc(2)) == path


def test_a_set_file_without_a_picture_field_is_reported_not_shown(tmp_path):
    project, index = human_set(tmp_path)
    set_file(index.folder, "old.marks.json", doc(1))
    (index.folder / "broken.marks.json").write_text("{not json", encoding="utf-8")
    index = fresh(index)
    assert dict(index.files) == {}
    (problem,) = index.problems
    assert (problem.section, problem.kind, problem.path) == ("internal", "annotations", str(index.folder))
    assert "old.marks.json" in problem.message and "broken.marks.json" in problem.message
    assert (index.folder / "old.marks.json").is_file()


def test_two_files_for_one_picture_show_the_first_and_report_the_second(tmp_path):
    project, index = human_set(tmp_path)
    first = set_file(index.folder, "a.marks.json", {"picture": "images/a.png", **doc(1)})
    set_file(index.folder, "b.marks.json", {"picture": "images/a.png", **doc(2)})
    index = fresh(index)
    assert index.file_for("images/a.png") == first
    (problem,) = index.problems
    assert "b.marks.json" in problem.message and "images/a.png" in problem.message


def test_written_files_keep_todays_fields_and_add_the_picture(tmp_path):
    project, index = human_set(tmp_path)
    path = write_document(index, "images/a.png", {**doc(1), "picture": "images/other.png"})
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert set(raw) == {"picture", "note", "distance", "marks"} and list(raw)[0] == "picture"
    assert raw["picture"] == "images/a.png"
    assert read_document(path) == {"picture": "images/a.png", **doc(1), "labels": {}, "areas": {}, "numbers": {}, "heat": {}, "landmarks": {}}
    assert not list(index.folder.glob("*.part"))


def test_a_file_that_cannot_be_read_reads_as_none(tmp_path):
    (tmp_path / "a.marks.json").write_text("{not json", encoding="utf-8")
    assert read_document(tmp_path / "a.marks.json") is None and read_document(tmp_path / "gone.marks.json") is None


def test_names_compare_in_one_unicode_form(tmp_path):
    project, index = human_set(tmp_path)
    name = "images/IMG 6456 ü.png"
    path = set_file(index.folder, "picture.marks.json", {"picture": unicodedata.normalize("NFD", name), **doc(1)})
    index = fresh(index)
    assert index.file_for(unicodedata.normalize("NFC", name)) == path
    assert index.file_for(unicodedata.normalize("NFD", name)) == path
    assert free_file_name(unicodedata.normalize("NFC", "ü"), [unicodedata.normalize("NFD", "ü.marks.json")]) \
        == unicodedata.normalize("NFC", "ü-2.marks.json")


def test_a_picture_with_spaces_and_accents_gets_a_file_named_after_it(tmp_path):
    project, index = human_set(tmp_path)
    path = write_document(index, "images/IMG 6456 ü.png", doc(1))
    assert path.name == "IMG 6456 ü.marks.json"
    assert fresh(index).file_for("images/IMG 6456 ü.png") == path


def test_the_picture_field_is_read_again_only_when_the_file_changes(tmp_path, monkeypatch):
    project, index = human_set(tmp_path)
    path = set_file(index.folder, "a.marks.json", {"picture": "images/a.png", **doc(1)})
    reads = []
    real = annotation_sets._picture_of
    monkeypatch.setattr(annotation_sets, "_picture_of", lambda p: reads.append(p) or real(p))
    cache = {}
    index_set(project, "internal", HUMAN, cache)
    index_set(project, "internal", HUMAN, cache)
    assert reads == [path]
    set_file(index.folder, "a.marks.json", {"picture": "images/renamed.png", **doc(12)})
    assert index_set(project, "internal", HUMAN, cache).file_for("images/renamed.png") == path
    assert reads == [path, path]


def test_a_label_that_is_empty_or_too_long_is_refused():
    assert check_label("  Plaque counts ") == "Plaque counts"
    assert check_label("x" * LABEL_MAX) == "x" * LABEL_MAX
    for label in ["", "   ", "x" * (LABEL_MAX + 1)]:
        with pytest.raises(ValueError):
            check_label(label)


def test_set_ids_are_short_and_differ_by_section_and_path():
    assert len(set_id("internal", "annotations/human/")) == 12
    assert set_id("internal", "annotations/human/") == set_id("internal", "annotations/human")
    assert set_id("internal", "annotations/human/") != set_id("external", "annotations/human/")
    assert set_id("internal", "annotations/human/") != set_id("internal", "annotations/other/")


def test_shown_sets_are_internal_then_external_marks_sets(tmp_path):
    original = SetEntry((tmp_path / "coco").as_posix() + "/", "Plaque counts", format="coco")
    outside = SetEntry((tmp_path / "marks").as_posix() + "/", "Outside marks")
    refused = SetEntry("../elsewhere/", "Refused")
    relative = SetEntry("relative/", "Not a full path")
    project = Project(tmp_path, CODE, "Plates", internal=Entries(annotations=(HUMAN, refused)),
                      external=Entries(annotations=(original, outside, relative)))
    assert shown_sets(project) == [("internal", HUMAN), ("external", outside)]
    with pytest.raises(ValueError, match="leaves the project folder"):
        index_set(project, "internal", refused, {})


def test_a_missing_set_folder_indexes_as_empty(tmp_path):
    project = Project(tmp_path, CODE, "Plates", internal=Entries(annotations=(HUMAN,)))
    index = index_set(project, "internal", HUMAN, {})
    assert dict(index.files) == {} and index.problems == () and index.id == set_id("internal", HUMAN.path)


def test_inferra_never_writes_into_an_external_set(tmp_path):
    outside = SetEntry((tmp_path / "far").as_posix() + "/", "Outside marks")
    (tmp_path / "far").mkdir()
    project = Project(tmp_path / "project", CODE, "Plates", external=Entries(annotations=(outside,)))
    index = index_set(project, "external", outside, {})
    with pytest.raises(ValueError, match="outside the project folder"):
        write_document(index, "images/a.png", doc(1))
    assert list((tmp_path / "far").iterdir()) == []


def test_a_set_is_found_by_its_label_whatever_its_capitals(tmp_path):
    outside = SetEntry("D:/marks/", "Outside marks")
    project = Project(tmp_path, CODE, "Plates", internal=Entries(annotations=(HUMAN,)),
                      external=Entries(annotations=(outside,)))
    assert find_set(project, "human ANNOTATIONS ") == HUMAN
    assert find_set(project, "Outside marks") is None and find_set(project, "Other") is None


def test_a_new_set_gets_its_own_folder(tmp_path):
    project = Project(tmp_path, CODE, "Plates", internal=Entries(annotations=(SetEntry("annotations/plaque-counts/", "Old"),)))
    (tmp_path / "annotations" / "plaque-counts-2").mkdir(parents=True)
    entry = new_set(project, " Plaque counts ", "csv", "D:/points.csv")
    assert entry == SetEntry("annotations/plaque-counts-3/", "Plaque counts", "csv", "points", (), "D:/points.csv")
    assert (tmp_path / "annotations" / "plaque-counts-3").is_dir()
    assert project.internal.annotations == (SetEntry("annotations/plaque-counts/", "Old"),)
    with pytest.raises(ValueError):
        new_set(project, "Plaque counts", "pdf", None)
    with pytest.raises(ValueError):
        new_set(project, "", "marks", None)
