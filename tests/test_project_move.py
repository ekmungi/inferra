"""Carrying out the move of a format 1 project to format 2: once, keeping every annotation, and putting every file
back when a step fails or the move is interrupted."""

import json
import sys

import pytest

import inferra.move_journal as move_journal
import inferra.move_v1 as move_v1
from conftest import format1_project, small_picture, snapshot
from inferra.annotation_sets import index_set
from inferra.move_plan import MoveRefused
from inferra.move_v1 import JOURNAL, MoveFailed, move_project, undo_journal
from inferra.project_file import file_name, read_project
from inferra.scoring import read_marks
from inferra.sources import media_id

CODE = "20261206a"


class PowerCut(BaseException):
    """Stands for the computer stopping halfway: nothing in Inferra catches it."""


def write_marks_file(path, marks, note="", distance=10):
    """A format 1 marks file, as Inferra writes one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"note": note, "distance": distance, "marks": [{"x": x, "y": y, "cls": cls} for x, y, cls in marks]}
    path.write_text(json.dumps(body, indent=1), encoding="utf-8")
    return path


def plates(folder, far=None):
    """A format 1 project with pictures, sidecars, marks, a subfolder and, when far is given, an outside folder."""
    format1_project(folder, files=[str(far)] if far else (), models=["nuclei"], layout={"panes": 2})
    for name in ("a.png", "b.png", "c.png", "sub/d.png"):
        small_picture(folder / name)
    (folder / "a.case.json").write_text('{"note": "", "seen": {}}', encoding="utf-8")
    write_marks_file(folder / "a.marks.json", [(1, 2, "plaque"), (3, 4, "plaque")], note="By A.")
    write_marks_file(folder / "sub" / "d.marks.json", [(5, 6, "debris")])
    if far:
        small_picture(far / "e.png")
        write_marks_file(folder / "marks" / f"e-{media_id(far / 'e.png')}.marks.json", [(7, 8, "plaque")])
    return folder


def failing_on(calls, error, real=move_v1._rename):
    """A stand-in for _rename that raises error on the given calls (counted from 1) and renames otherwise."""
    count = {"n": 0}
    calls = {calls} if isinstance(calls, int) else set(calls)

    def rename(source, target):
        count["n"] += 1
        if count["n"] in calls:
            raise error
        return real(source, target)

    return rename


def test_a_format_1_project_moves_and_keeps_its_old_file(tmp_path):
    folder = plates(tmp_path / "plates")
    original = read_marks(folder / "a.marks.json")
    project = move_project(folder, CODE)
    moved = folder / "annotations" / "human" / "a.marks.json"
    assert (folder / "images" / "a.png").is_file() and (folder / "images" / "a.case.json").is_file()
    assert (folder / "project.json.v1").is_file() and not (folder / "project.json").exists()
    assert json.loads(moved.read_text(encoding="utf-8"))["picture"] == "images/a.png"
    assert read_marks(moved) == original  # counts and scores cannot change
    assert not (folder / JOURNAL).exists() and project.id == CODE
    assert read_project(folder) == project and (folder / file_name(CODE)).is_file()
    assert (folder / "sub" / "d.png").is_file() and not (folder / "sub" / "d.marks.json").exists()


def test_every_annotation_is_found_again_by_its_picture(tmp_path):
    far = tmp_path / "far" / "plates"
    folder = plates(tmp_path / "plates", far)
    before = {"images/a.png": read_marks(folder / "a.marks.json"),
              "sub/d.png": read_marks(folder / "sub" / "d.marks.json"),
              "plates/e.png": read_marks(next((folder / "marks").iterdir()))}
    outside = snapshot(far)
    project = move_project(folder, CODE)
    index = index_set(project, "internal", project.internal.annotations[0], {})
    assert {name: read_marks(index.file_for(name)) for name in before} == before
    assert project.internal.annotations[0].classes == ("plaque", "debris")
    assert snapshot(far) == outside  # nothing outside the project folder changes


def test_a_move_that_fails_on_a_locked_file_puts_every_file_back(tmp_path, monkeypatch):
    folder = plates(tmp_path / "plates")
    before = snapshot(folder)
    monkeypatch.setattr(move_v1, "_rename", failing_on(3, PermissionError(13, "The file is in use by another program")))
    with pytest.raises(MoveFailed, match="in use") as failed:
        move_project(folder, CODE)
    assert snapshot(folder) == before and failed.value.left_behind == ()


def test_a_failure_at_any_step_leaves_the_folder_exactly_as_it_was(tmp_path, monkeypatch):
    calls = {"n": 0}
    real = move_v1._rename

    def counting(source, target):
        calls["n"] += 1
        return real(source, target)

    monkeypatch.setattr(move_v1, "_rename", counting)
    far = tmp_path / "far" / "plates"
    move_project(plates(tmp_path / "counted", far), CODE)
    for n in range(1, calls["n"] + 1):
        folder = plates(tmp_path / f"run{n}", far)
        before = snapshot(folder)
        monkeypatch.setattr(move_v1, "_rename", failing_on(n, OSError(5, "Access is denied")))
        with pytest.raises(MoveFailed, match="Access is denied"):
            move_project(folder, CODE)
        assert snapshot(folder) == before, f"failing at rename {n} left the folder changed"


@pytest.mark.parametrize("broken", ["_write_bytes", "write_project"])
def test_a_failure_while_writing_a_file_puts_every_file_back(tmp_path, monkeypatch, broken):
    far = tmp_path / "far" / "plates"
    folder = plates(tmp_path / "plates", far)
    before = snapshot(folder)

    def refuse(*args, **kwargs):
        raise OSError(28, "There is not enough space on the disk")

    monkeypatch.setattr(move_v1, broken, refuse)
    with pytest.raises(MoveFailed, match="not enough space"):
        move_project(folder, CODE)
    assert snapshot(folder) == before


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses to rename an open file")
def test_a_file_held_open_on_windows_stops_the_move_cleanly(tmp_path):
    folder = plates(tmp_path / "plates")
    before = snapshot(folder)
    with open(folder / "b.png", "rb"):
        with pytest.raises(MoveFailed):
            move_project(folder, CODE)
    assert snapshot(folder) == before


def test_a_move_that_cannot_undo_a_step_keeps_its_journal_and_the_next_start_finishes_it(tmp_path, monkeypatch):
    folder = plates(tmp_path / "plates")
    before = snapshot(folder)
    # the fourth move (c.png) fails, and so does putting back the third (b.png, held open by now)
    in_use = PermissionError(13, "The file is in use by another program")
    monkeypatch.setattr(move_v1, "_rename", failing_on({4, 5}, in_use))
    with pytest.raises(MoveFailed, match="next start") as failed:
        move_project(folder, CODE)
    assert any("b.png" in item for item in failed.value.left_behind)
    assert (folder / JOURNAL).is_file() and (folder / "images" / "b.png").is_file()
    monkeypatch.undo()
    assert undo_journal(folder) is True
    assert snapshot(folder) == before




def test_a_start_that_still_cannot_put_a_file_back_keeps_the_journal(tmp_path, monkeypatch):
    folder = plates(tmp_path / "plates")
    before = snapshot(folder)
    in_use = PermissionError(13, "The file is in use by another program")
    monkeypatch.setattr(move_v1, "_rename", failing_on({4, 5}, in_use))
    with pytest.raises(MoveFailed):
        move_project(folder, CODE)
    monkeypatch.setattr(move_journal, "rename_new", failing_on(1, in_use))
    with pytest.raises(MoveFailed, match="next start") as failed:
        undo_journal(folder)
    assert any("b.png" in item for item in failed.value.left_behind) and (folder / JOURNAL).is_file()
    monkeypatch.undo()
    assert undo_journal(folder) is True and snapshot(folder) == before

def test_a_picture_name_that_could_not_be_taken_out_is_taken_out_at_the_next_start(tmp_path, monkeypatch):
    folder = plates(tmp_path / "plates")
    before = snapshot(folder)
    calls = {"n": 0}
    real = move_v1._write_bytes

    def write(path, data):
        calls["n"] += 1
        if calls["n"] in (2, 3):  # the second marks file cannot be written, nor the first written back
            raise OSError(5, "Access is denied")
        return real(path, data)

    monkeypatch.setattr(move_v1, "_write_bytes", write)
    with pytest.raises(MoveFailed) as failed:
        move_project(folder, CODE)
    assert len(failed.value.left_behind) == 1 and "a.marks.json" in failed.value.left_behind[0]
    assert "picture" in json.loads((folder / "a.marks.json").read_text(encoding="utf-8"))
    monkeypatch.undo()
    assert undo_journal(folder) is True
    assert snapshot(folder) == before

def test_a_move_cut_off_halfway_is_put_back_at_the_next_start(tmp_path, monkeypatch):
    far = tmp_path / "far" / "plates"
    folder = plates(tmp_path / "plates", far)
    before = snapshot(folder)
    renames = 4 + 3  # a.png, a.case.json, b.png, c.png, then the three marks files
    monkeypatch.setattr(move_v1, "_rename", failing_on(renames + 1, PowerCut()))  # cut while renaming project.json
    with pytest.raises(PowerCut):
        move_project(folder, CODE)
    assert (folder / file_name(CODE)).is_file() and (folder / JOURNAL).is_file()
    assert json.loads((folder / "annotations" / "human" / "a.marks.json").read_text(encoding="utf-8"))["picture"]
    monkeypatch.undo()
    assert undo_journal(folder) is True
    assert snapshot(folder) == before


def test_a_finished_move_whose_journal_was_left_is_kept(tmp_path, monkeypatch):
    folder = plates(tmp_path / "plates")
    monkeypatch.setattr(move_v1, "_drop_journal", lambda folder: None)  # stopped right before removing its journal
    project = move_project(folder, CODE)
    monkeypatch.undo()
    moved = snapshot(folder)
    moved.pop(JOURNAL)
    assert undo_journal(folder) is False
    assert snapshot(folder) == moved and read_project(folder) == project


def test_a_folder_without_a_journal_has_nothing_to_put_back(tmp_path):
    folder = plates(tmp_path / "plates")
    before = snapshot(folder)
    assert undo_journal(folder) is False and snapshot(folder) == before


def test_a_journal_that_cannot_be_read_is_kept_and_reported(tmp_path):
    folder = plates(tmp_path / "plates")
    (folder / JOURNAL).write_text("{not json", encoding="utf-8")
    with pytest.raises(MoveFailed, match="cannot be read"):
        undo_journal(folder)
    assert (folder / JOURNAL).is_file()


def test_a_journal_naming_a_place_outside_the_folder_is_refused(tmp_path):
    folder = plates(tmp_path / "plates")
    outside = small_picture(tmp_path / "elsewhere.png")
    record = {"moves": [["a.png", "../elsewhere.png"]], "marks": [], "copies": [], "made": [],
              "project_file": file_name(CODE)}
    (folder / JOURNAL).write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(MoveFailed, match="cannot be read"):
        undo_journal(folder)
    assert outside.is_file() and (folder / "a.png").is_file()


def test_a_project_with_spaces_and_accents_moves_and_finds_its_annotations(tmp_path):
    folder = format1_project(tmp_path / "Plaque plates é")
    small_picture(folder / "IMG 6456 ü.png")
    write_marks_file(folder / "IMG 6456 ü.marks.json", [(1, 2, "plaque")])
    project = move_project(folder, CODE)
    index = index_set(project, "internal", project.internal.annotations[0], {})
    assert index.file_for("images/IMG 6456 ü.png").name == "IMG 6456 ü.marks.json"
    assert (folder / "images" / "IMG 6456 ü.png").is_file()


def test_a_moved_project_is_not_moved_again(tmp_path):
    folder = plates(tmp_path / "plates")
    move_project(folder, CODE)
    after = snapshot(folder)
    with pytest.raises(MoveRefused):
        move_project(folder, "20261206b")
    assert snapshot(folder) == after


def test_a_refused_move_writes_no_journal(tmp_path):
    folder = plates(tmp_path / "plates")
    small_picture(folder / "images" / "a.png")
    before = snapshot(folder)
    with pytest.raises(MoveRefused):
        move_project(folder, CODE)
    assert snapshot(folder) == before
