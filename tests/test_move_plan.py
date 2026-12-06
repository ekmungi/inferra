"""Planning the move of a format 1 project to format 2: what would move where, worked out without touching the disk."""

import json

import pytest

from conftest import format1_project, small_picture, snapshot
from inferra.move_plan import HUMAN_LABEL, HUMAN_SET, V1_SUFFIX, MarksMove, MoveRefused, plan_move
from inferra.project_file import Entries, Project, SetEntry, file_name, write_project
from inferra.sources import media_id

CODE = "20261206a"


def write_marks_file(path, marks, note="", distance=10):
    """A format 1 marks file, as Inferra writes one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"note": note, "distance": distance, "marks": [{"x": x, "y": y, "cls": cls} for x, y, cls in marks]}
    path.write_text(json.dumps(body, indent=1), encoding="utf-8")
    return path


def planned(folder, code=CODE):
    """The plan for a folder, checking that planning changed nothing in it."""
    before = snapshot(folder)
    plan = plan_move(folder, code)
    assert snapshot(folder) == before
    return plan


def moves_of(plan):
    """The planned file moves as (source, target) paths relative to the project folder."""
    return {(m.source.relative_to(plan.folder).as_posix(), m.target.relative_to(plan.folder).as_posix())
            for m in plan.moves}


def test_pictures_and_their_sidecars_go_to_images(tmp_path):
    folder = format1_project(tmp_path / "plates")
    small_picture(folder / "a.png")
    for name in ("a.case.json", "a.png.json", "a.json", "notes.txt"):
        (folder / name).write_text("{}", encoding="utf-8")
    (folder / "layout.json").write_text('{"panes": 2}', encoding="utf-8")
    plan = planned(folder)
    assert moves_of(plan) == {("a.png", "images/a.png"), ("a.case.json", "images/a.case.json"),
                              ("a.png.json", "images/a.png.json"), ("a.json", "images/a.json")}
    assert plan.folders == (folder / "images", folder / "annotations")
    assert plan.marks == () and plan.left == ()


def test_files_inferra_keeps_for_itself_are_never_taken_as_sidecars(tmp_path):
    folder = format1_project(tmp_path / "plates")
    for name in ("project.png", "layout.png", "x.marks.png"):
        small_picture(folder / name)
    (folder / "layout.json").write_text("{}", encoding="utf-8")
    write_marks_file(folder / "x.marks.json", [(1, 2, "spot")])
    plan = planned(folder)
    assert moves_of(plan) == {("project.png", "images/project.png"), ("layout.png", "images/layout.png"),
                              ("x.marks.png", "images/x.marks.png")}


def test_marks_beside_pictures_go_to_the_human_set_with_their_picture(tmp_path):
    folder = format1_project(tmp_path / "plates")
    small_picture(folder / "a.png")
    write_marks_file(folder / "a.marks.json", [(1, 2, "plaque")])
    plan = planned(folder)
    assert plan.marks == (MarksMove(folder / "a.marks.json", folder / "annotations" / "human" / "a.marks.json",
                                    "images/a.png"),)
    assert plan.folders == (folder / "images", folder / "annotations", folder / "annotations" / "human")


def test_marks_of_outside_pictures_are_matched_by_their_media_id(tmp_path):
    far = tmp_path / "far" / "plates"
    small_picture(far / "far.png")
    folder = format1_project(tmp_path / "plates", files=[str(far)])
    write_marks_file(folder / "marks" / f"far-{media_id(far / 'far.png')}.marks.json", [(3, 4, "plaque")])
    write_marks_file(folder / "marks" / "ghost-0123456789ab.marks.json", [(5, 6, "plaque")])
    plan = planned(folder)
    assert plan.marks == (MarksMove(folder / "marks" / f"far-{media_id(far / 'far.png')}.marks.json",
                                    folder / "annotations" / "human" / "far.marks.json", "plates/far.png"),)
    assert plan.left == ("marks/ghost-0123456789ab.marks.json",)


def test_marks_beside_outside_pictures_are_copied_into_the_human_set_unless_the_marks_folder_has_them(tmp_path):
    far = tmp_path / "far" / "plates"
    small_picture(far / "b.png")
    small_picture(far / "c.png")
    write_marks_file(far / "b.marks.json", [(1, 1, "plaque")])
    write_marks_file(far / "c.marks.json", [(2, 2, "plaque")])
    folder = format1_project(tmp_path / "plates", files=[str(far)])
    write_marks_file(folder / "marks" / f"c-{media_id(far / 'c.png')}.marks.json", [(9, 9, "plaque")])
    outside = snapshot(far)
    plan = planned(folder)
    assert plan.copies == (MarksMove(far / "b.marks.json", folder / "annotations" / "human" / "b.marks.json",
                                     "plates/b.png"),)
    assert [m.picture for m in plan.marks] == ["plates/c.png"]
    assert snapshot(far) == outside


def test_subfolders_with_pictures_stay_where_they_are_and_are_listed(tmp_path):
    folder = format1_project(tmp_path / "plates")
    small_picture(folder / "a.png")
    small_picture(folder / "sub" / "b.png")
    small_picture(folder / "marks" / "m.png")
    small_picture(folder / ".hidden" / "h.png")
    (folder / "empty").mkdir()
    plan = planned(folder)
    assert plan.project.internal.images == ("images/", "sub/")
    assert moves_of(plan) == {("a.png", "images/a.png")}


def test_marks_beside_pictures_in_subfolders_go_to_the_human_set(tmp_path):
    folder = format1_project(tmp_path / "plates")
    small_picture(folder / "a.png")
    small_picture(folder / "sub" / "deeper" / "a.png")
    write_marks_file(folder / "a.marks.json", [(1, 2, "plaque")])
    write_marks_file(folder / "sub" / "deeper" / "a.marks.json", [(3, 4, "plaque")])
    write_marks_file(folder / "sub" / "stray.marks.json", [(5, 6, "plaque")])
    plan = planned(folder)
    human = folder / "annotations" / "human"
    assert plan.marks == (MarksMove(folder / "a.marks.json", human / "a.marks.json", "images/a.png"),
                          MarksMove(folder / "sub" / "deeper" / "a.marks.json", human / "a-2.marks.json",
                                    "sub/deeper/a.png"))
    assert plan.left == ()


def test_a_shared_stem_gives_the_marks_to_the_first_picture_that_is_not_a_video(tmp_path):
    folder = format1_project(tmp_path / "plates")
    small_picture(folder / "a.png")
    small_picture(folder / "a.jpg")
    (folder / "a.avi").write_bytes(b"not really a video")
    write_marks_file(folder / "a.marks.json", [(1, 2, "plaque")])
    write_marks_file(folder / "lost.marks.json", [(1, 2, "plaque")])
    plan = planned(folder)
    assert [m.picture for m in plan.marks] == ["images/a.jpg"]
    assert plan.left == ("lost.marks.json",)


def test_a_marks_file_that_cannot_be_read_or_names_a_picture_already_stays_and_is_named(tmp_path):
    folder = format1_project(tmp_path / "plates")
    small_picture(folder / "a.png")
    small_picture(folder / "b.png")
    (folder / "a.marks.json").write_text("{not json", encoding="utf-8")
    (folder / "b.marks.json").write_text(json.dumps({"picture": "x.png", "marks": []}), encoding="utf-8")
    plan = planned(folder)
    assert plan.marks == () and plan.left == ("a.marks.json", "b.marks.json")
    assert plan.project.internal.annotations == ()


def test_the_format_2_project_keeps_files_models_layout_and_one_human_set(tmp_path):
    unplugged, elsewhere = str(tmp_path / "E-drive" / "plates"), str(tmp_path / "models" / "exp-004")
    folder = format1_project(tmp_path / "plates", files=[unplugged], models=["nuclei", elsewhere],
                             layout={"panes": 4, "line_up": ["marks", "nuclei"]}, name="Viral plaques",
                             note="Plates from May.", mpp=0.5)
    small_picture(folder / "a.png")
    small_picture(folder / "b.png")
    write_marks_file(folder / "a.marks.json", [(1, 2, "plaque")])
    write_marks_file(folder / "b.marks.json", [(1, 2, "plaque"), (3, 4, "debris")])
    plan = planned(folder)
    assert plan.project == Project(
        folder, CODE, "Viral plaques", note="Plates from May.", mpp=0.5,
        internal=Entries(images=("images/",), annotations=(SetEntry(HUMAN_SET, HUMAN_LABEL, "marks", "points",
                                                                    ("plaque", "debris")),)),
        external=Entries(images=(unplugged,)), models=("nuclei", elsewhere),
        layout={"panes": 4, "line_up": ["marks", "nuclei"]})
    assert (HUMAN_SET, HUMAN_LABEL, V1_SUFFIX) == ("annotations/human/", "Human annotations", ".v1")


def test_a_project_without_marks_lists_no_set(tmp_path):
    folder = format1_project(tmp_path / "plates")
    small_picture(folder / "a.png")
    assert planned(folder).project.internal.annotations == ()


def test_a_target_that_exists_refuses_the_move_before_anything_changes(tmp_path):
    folder = format1_project(tmp_path / "plates")
    small_picture(folder / "a.png")
    small_picture(folder / "images" / "a.png")
    before = snapshot(folder)
    with pytest.raises(MoveRefused, match="images/a.png"):
        plan_move(folder, CODE)
    assert snapshot(folder) == before


def test_a_mirax_slide_takes_its_data_folder_along(tmp_path):
    folder = format1_project(tmp_path / "plates")
    (folder / "s.mrxs").write_bytes(b"slide")
    (folder / "s").mkdir()
    (folder / "s" / "Slidedat.ini").write_text("[GENERAL]", encoding="utf-8")
    (folder / "s" / "Data0000.dat").write_bytes(b"data")
    plan = planned(folder)
    assert moves_of(plan) == {("s.mrxs", "images/s.mrxs"), ("s", "images/s")}
    assert plan.project.internal.images == ("images/",)


def test_a_folder_without_a_format_1_file_is_refused(tmp_path):
    (tmp_path / "plain").mkdir()
    with pytest.raises(MoveRefused, match="project.json"):
        plan_move(tmp_path / "plain", CODE)


def test_an_unreadable_format_1_file_is_refused(tmp_path):
    folder = tmp_path / "plates"
    folder.mkdir()
    (folder / "project.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(MoveRefused, match="cannot be read"):
        plan_move(folder, CODE)


def test_a_folder_that_was_moved_already_is_refused(tmp_path):
    folder = format1_project(tmp_path / "plates")
    (folder / ("project.json" + V1_SUFFIX)).write_text("{}", encoding="utf-8")
    with pytest.raises(MoveRefused, match="project.json.v1"):
        plan_move(folder, CODE)


def test_a_folder_with_a_format_2_file_is_refused(tmp_path):
    folder = tmp_path / "plates"
    folder.mkdir()
    write_project(Project(folder, "20261205a", "Plates"))
    format1_project(folder)
    with pytest.raises(MoveRefused, match=file_name("20261205a")):
        plan_move(folder, CODE)


def test_a_folder_with_an_unfinished_move_is_refused(tmp_path):
    folder = format1_project(tmp_path / "plates")
    (folder / ".inferra-move.json").write_text("{}", encoding="utf-8")
    with pytest.raises(MoveRefused, match="not finished"):
        plan_move(folder, CODE)

