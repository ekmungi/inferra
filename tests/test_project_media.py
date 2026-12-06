"""What a project uses: the pictures under its internal and external images entries, and the entries that are missing."""

from PIL import Image

from inferra.project_file import Entries, Problem, Project, SetEntry, as_entry
from inferra.project_media import entry_problems, list_media, missing_prefixes, name_prefix, resolved
from inferra.sources import media_id

CODE = "20261206a"


def picture(path, size=(20, 10)):
    """Write a small white picture at path, making its folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, "white").save(path)
    return path


def test_entries_list_their_files_under_the_names_the_project_gives_them(tmp_path):
    folder, far = tmp_path / "project", tmp_path / "far"
    for name in ["images/a.png", "images/sub/b.png", "images/.hidden/h.png", "loose.png"]:
        picture(folder / name)
    (folder / "images" / "notes.txt").write_text("notes", encoding="utf-8")
    picture(far / "plates" / "c.png")
    picture(far / "single.png")
    project = Project(folder, CODE, "Plates", internal=Entries(images=("images/",)),
                      external=Entries(images=(as_entry(str(far / "plates"), True), as_entry(str(far / "single.png"), False))))
    media = list_media(project)
    assert [m.name for m in media] == ["images/a.png", "images/sub/b.png", "plates/c.png", "single.png"]
    assert {m.project for m in media} == {CODE}  # loose.png is covered by no entry
    assert media[0].id == media_id(folder / "images" / "a.png") and media[0].kind == "picture"


def test_the_whole_folder_entry_lists_everything_inside_it(tmp_path):
    picture(tmp_path / "images" / "a.png")
    picture(tmp_path / "loose.png")
    project = Project(tmp_path, CODE, "Plates", internal=Entries(images=("./",)))
    assert [m.name for m in list_media(project)] == ["images/a.png", "loose.png"]


def test_an_internal_file_entry_is_named_by_its_path_in_the_folder(tmp_path):
    picture(tmp_path / "shots" / "a.png")
    (tmp_path / "shots" / "notes.txt").write_text("notes", encoding="utf-8")
    project = Project(tmp_path, CODE, "Plates", internal=Entries(images=("shots/a.png", "shots/notes.txt")))
    assert [m.name for m in list_media(project)] == ["shots/a.png"]


def test_a_file_named_by_two_entries_is_listed_once(tmp_path):
    picture(tmp_path / "images" / "a.png")
    project = Project(tmp_path, CODE, "Plates", internal=Entries(images=("images/", "images/a.png", "./")),
                      external=Entries(images=(as_entry(str(tmp_path / "images"), True),)))
    assert [m.name for m in list_media(project)] == ["images/a.png"]


def test_a_missing_external_folder_is_reported_and_the_internal_pictures_still_list(tmp_path):
    folder = tmp_path / "project"
    picture(folder / "images" / "a.png")
    unplugged = tmp_path / "E-drive" / "plates"  # never made: the drive is not plugged in
    project = Project(folder, CODE, "Plates", internal=Entries(images=("images/",)),
                      external=Entries(images=(str(unplugged),)))
    assert [m.name for m in list_media(project)] == ["images/a.png"]
    assert entry_problems(project) == [Problem("external", "images", str(unplugged))]
    assert missing_prefixes(project) == ("plates/",)


def test_a_missing_file_entry_is_known_by_its_name(tmp_path):
    project = Project(tmp_path, CODE, "Plates", external=Entries(images=(str(tmp_path / "gone" / "a.png"),)))
    assert missing_prefixes(project) == ("a.png",)


def test_missing_internal_entries_and_set_folders_are_reported_with_full_paths(tmp_path):
    folder = tmp_path / "project"
    picture(folder / "images" / "a.png")
    (folder / "annotations" / "human").mkdir(parents=True)
    project = Project(folder, CODE, "Plates",
                      internal=Entries(images=("images/", "gone.png"),
                                       annotations=(SetEntry("annotations/human/", "Human annotations"),
                                                    SetEntry("annotations/old/", "Old")),
                                       other=("notes",)))
    assert entry_problems(project) == [Problem("internal", "images", str(folder / "gone.png")),
                                       Problem("internal", "annotations", str(folder / "annotations" / "old")),
                                       Problem("internal", "other", str(folder / "notes"))]
    assert missing_prefixes(project) == ("gone.png",)


def test_an_internal_entry_that_leaves_the_folder_is_reported_and_not_listed(tmp_path):
    folder = tmp_path / "project"
    picture(tmp_path / "outside" / "a.png")
    folder.mkdir()
    project = Project(folder, CODE, "Plates", internal=Entries(images=("../outside/",)))
    assert list_media(project) == []
    (problem,) = entry_problems(project)
    assert problem.section == "internal" and "leaves the project folder" in problem.message
    assert missing_prefixes(project) == ()


def test_an_external_entry_that_is_not_a_full_path_is_reported_and_not_listed(tmp_path):
    project = Project(tmp_path, CODE, "Plates", external=Entries(images=("plates/",)))
    assert list_media(project) == []
    (problem,) = entry_problems(project)
    assert problem.section == "external" and "full path" in problem.message


def test_names_and_places_follow_the_section(tmp_path):
    project, far = Project(tmp_path / "project", CODE, "Plates"), tmp_path / "far" / "plates"
    picture(far / "a.png")
    assert resolved(project, "internal", "images/") == tmp_path / "project" / "images"
    assert resolved(project, "external", as_entry(str(far), True)) == resolved(project, "external", str(far)) == far
    assert name_prefix(project, "internal", "images/") == "images/"
    assert name_prefix(project, "internal", "images/sub") == "images/sub/"
    assert name_prefix(project, "internal", "./") == ""
    assert name_prefix(project, "external", str(far)) == "plates/"
    assert name_prefix(project, "external", str(far / "a.png")) == "a.png"
