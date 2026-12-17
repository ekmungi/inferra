"""The project list rules: new projects get the next code of the day, outside projects are remembered and can be
closed, data-folder projects cannot, and opened folders become format 2 or are listed with the reason they cannot."""

import json
import shutil
from datetime import date

import pytest

import inferra.project_actions as project_actions
from conftest import format1_project, small_picture, snapshot
from inferra.library import Library
from inferra.migration import OLD_PROJECT_FILE
from inferra.move_v1 import MoveFailed
from inferra.project_file import fallback_id, file_name, with_entries, write_project
from inferra.project_list import new_project_folder, read_outside
from inferra.projects import PROJECT_FILE
from inferra.scoring import read_marks

DAY = date(2026, 12, 6)


def library(tmp_path):
    """A Library on tmp_path/data, prepared as the server prepares it at start, on DAY."""
    lib = Library(tmp_path / "data", tmp_path / "models", device="cpu", clock=lambda: DAY)
    lib.prepare()
    return lib


def ids(lib):
    """The listed projects by id."""
    return {p["id"]: p for p in lib.projects()}


def raising(error):
    """A stand-in that raises error whatever it is given."""
    def fail(*args, **kwargs):
        raise error
    return fail


def test_a_second_project_made_the_same_day_gets_the_next_letter(tmp_path):
    lib = library(tmp_path)
    assert lib.create_project("Plates") == "20261206a" and lib.create_project("Wells") == "20261206b"
    assert (tmp_path / "data" / "Wells" / "project_inferra_20261206b.json").is_file()


def test_a_project_made_elsewhere_is_remembered_in_the_outside_list(tmp_path):
    lib = library(tmp_path)
    made = lib.create_project("Plates", parent=tmp_path / "D-drive")
    assert read_outside(tmp_path / "data") == [(tmp_path / "D-drive" / "Plates").resolve()]
    assert not ids(lib)[made]["inside_data"]
    assert list(ids(library(tmp_path))) == [made]  # a restart lists it again


def test_a_data_folder_project_cannot_be_closed_and_an_outside_one_closes_without_changes(tmp_path):
    lib = library(tmp_path)
    inside_id = lib.create_project("Inside")
    far = tmp_path / "far" / "plates"
    small_picture(far / "well.png")
    outside_id = lib.open_project(far)
    (media_id,) = lib.media(outside_id)
    lib.source(media_id)
    with pytest.raises(ValueError, match="data folder"):
        lib.close_project(inside_id)
    assert inside_id in ids(lib)
    before = snapshot(far)
    lib.close_project(outside_id)
    assert outside_id not in ids(lib) and snapshot(far) == before
    assert lib.media(outside_id) == {} and read_outside(tmp_path / "data") == []
    assert lib.open_project(far) == outside_id  # and it opens again as it was


def test_opening_a_format_1_folder_moves_it(tmp_path):
    far = format1_project(tmp_path / "far" / "old", models=["blob-finder"])
    small_picture(far / "a.png")
    (far / "a.marks.json").write_text(json.dumps({"note": "", "distance": 9, "marks": [{"x": 1, "y": 2, "cls": "c"}]}))
    original = read_marks(far / "a.marks.json")
    lib = library(tmp_path)
    made = lib.open_project(far)
    assert made == "20261206a" and (far / "images" / "a.png").is_file() and (far / "project.json.v1").is_file()
    (item,) = lib.media(made).values()
    assert item.name == "images/a.png" and lib.marks(item.id) == original
    assert read_outside(tmp_path / "data") == [far.resolve()]


def test_opening_a_plain_folder_adopts_it_without_moving_anything(tmp_path):
    far = tmp_path / "far" / "plates"
    small_picture(far / "well.png")
    small_picture(far / "sub" / "deep.png")
    before = snapshot(far)
    lib = library(tmp_path)
    made = lib.open_project(far)
    after = snapshot(far)
    after.pop(file_name(made))
    assert after == before and not (far / PROJECT_FILE).exists()
    assert sorted(m.name for m in lib.media(made).values()) == ["sub/deep.png", "well.png"]
    assert lib.open_project(far) == made  # opening it again only chooses it


def test_a_whole_drive_or_a_missing_folder_is_refused(tmp_path):
    lib = library(tmp_path)
    with pytest.raises(ValueError, match="whole drive"):
        lib.open_project(tmp_path.anchor)
    with pytest.raises(ValueError, match="not a folder"):
        lib.open_project(tmp_path / "missing")


def test_the_data_folder_and_folders_deep_inside_it_are_refused(tmp_path):
    lib = library(tmp_path)
    inside = lib.create_project("Plates")
    data = tmp_path / "data"
    for folder in (data, data / "Plates" / "images"):
        before = snapshot(data)
        with pytest.raises(ValueError, match="data folder"):
            lib.open_project(folder)
        assert snapshot(data) == before
    assert lib.open_project(data / "Plates") == inside  # a project folder of the data folder is only chosen


def test_a_folder_with_two_project_files_is_listed_with_an_error_naming_both(tmp_path):
    far = tmp_path / "far" / "plates"
    far.mkdir(parents=True)
    for code in ("20261201a", "20261202a"):
        (far / file_name(code)).write_text(json.dumps({"format": 2, "id": code, "name": "Plates"}), encoding="utf-8")
    lib = library(tmp_path)
    made = lib.open_project(far)
    assert made == fallback_id(far)
    error = ids(lib)[made]["error"]
    assert file_name("20261201a") in error and file_name("20261202a") in error
    assert read_outside(tmp_path / "data") == [far.resolve()]


def test_a_copied_project_is_flagged_in_the_data_folder_and_refused_when_opened(tmp_path):
    data = tmp_path / "data"
    original = new_project_folder(data, "Plates", "20261201a")
    shutil.copytree(data / "Plates", data / "Plates copy")
    far = tmp_path / "far" / "Plates elsewhere"
    shutil.copytree(data / "Plates", far)
    lib = library(tmp_path)
    listed = {p["folder"]: p for p in lib.projects()}
    assert listed[str(data / "Plates")]["id"] == original.id and listed[str(data / "Plates copy")]["error"]
    with pytest.raises(FileExistsError) as refused:
        lib.open_project(far)
    assert str(data / "Plates") in str(refused.value) and str(far.resolve()) in str(refused.value)
    assert read_outside(data) == []


def test_a_failed_move_when_opening_lists_the_folder_with_its_reason(tmp_path, monkeypatch):
    far = format1_project(tmp_path / "far" / "old")
    small_picture(far / "b.png")
    before = snapshot(far)
    lib = library(tmp_path)
    monkeypatch.setattr(project_actions, "move_project",
                        raising(MoveFailed("The file b.png is in use by another program.", ())))
    made = lib.open_project(far)
    assert made == fallback_id(far) and "in use" in ids(lib)[made]["error"]
    assert snapshot(far) == before and read_outside(tmp_path / "data") == [far.resolve()]
    monkeypatch.undo()
    moved = lib.open_project(far)  # opening it again tries the move again
    assert moved == "20261206a" and ids(lib)[moved]["error"] == "" and (far / "images" / "b.png").is_file()


def test_a_failed_move_when_opening_is_tried_again_when_opened_again_after_a_start(tmp_path, monkeypatch):
    far = format1_project(tmp_path / "far" / "old")
    small_picture(far / "b.png")
    lib = library(tmp_path)
    monkeypatch.setattr(project_actions, "move_project", raising(MoveFailed("The file b.png is in use.", ())))
    lib.open_project(far)
    monkeypatch.undo()
    restarted = library(tmp_path)
    (listed,) = restarted.projects()
    assert listed["error"] == OLD_PROJECT_FILE and (far / "b.png").is_file()  # a start leaves it as it is
    restarted.open_project(far)
    (listed,) = restarted.projects()
    assert listed["error"] == "" and (far / "images" / "b.png").is_file()


def test_an_outside_project_on_a_missing_drive_stays_in_the_list(tmp_path):
    far = tmp_path / "E-drive" / "plates"
    small_picture(far / "well.png")
    lib = library(tmp_path)
    made = lib.open_project(far)
    far.rename(tmp_path / "E-drive" / "away")  # the drive is unplugged
    lib.forget_scan()
    assert made not in ids(lib) and read_outside(tmp_path / "data") == [far.resolve()]
    restarted = library(tmp_path)
    assert made not in ids(restarted) and read_outside(tmp_path / "data") == [far.resolve()]
    (tmp_path / "E-drive" / "away").rename(far)  # and plugged in again
    restarted.forget_scan()
    assert made in ids(restarted)


def test_a_missing_external_folder_opens_with_its_internal_pictures(tmp_path):
    data = tmp_path / "data"
    project = new_project_folder(data, "Plates", "20261201a")
    small_picture(data / "Plates" / "images" / "a.png")
    unplugged = tmp_path / "E-drive" / "plates"
    write_project(with_entries(project, "external", [unplugged.as_posix() + "/"]))
    (listed,) = library(tmp_path).projects()
    assert listed["files"] == 1 and listed["error"] == ""
    assert listed["cover"] == next(iter(library(tmp_path).media(listed["id"])))  # the picture that stands for the project
    assert listed["problems"] == [{"section": "external", "kind": "images", "path": str(unplugged)}]


@pytest.mark.parametrize("save", ["settings", "files", "model", "new set", "updated set"])
def test_every_app_save_keeps_the_handover_record(tmp_path, save):
    from conftest import write_model
    from handover_kit import write_handover_project
    from inferra.handover_record import Handover
    from inferra.project_file import SetEntry, read_project

    record = Handover(str(tmp_path / "h"), "plates-k3x9q2", "b" * 64, images=(str(tmp_path / "h" / "p1.png"),),
                      annotations=str(tmp_path / "h" / "ground-truth") + "/",
                      models=(("unet", str(tmp_path / "far" / "unet")),))
    folder = write_handover_project(tmp_path / "data" / "Plates", "20261209a", record)
    lib = library(tmp_path)
    if save == "settings":
        lib.save_settings("20261209a", "Plates 2", "A note.", None, [])
    elif save == "files":
        lib.add_files("20261209a", [small_picture(tmp_path / "elsewhere" / "w1.png")])
    elif save == "model":
        lib.add_model_to("20261209a", write_model(tmp_path / "far" / "other", {"adapter": "builtin:onnx"}))
    elif save == "new set":
        lib.add_set("20261209a", "Mine", "marks", None)
    else:
        lib.update_set("20261209a", SetEntry("annotations/mine/", "Mine", classes=("plaque",)))
    raw = json.loads((folder / file_name("20261209a")).read_text("utf-8"))
    assert raw["format"] == 3 and read_project(folder).handover == record
    assert raw != {} and (save != "settings" or raw["name"] == "Plates 2")


def holding(folder, seconds):
    """A thread that holds the shared lock in folder for seconds, as another program would; returned once held."""
    import threading
    import time

    from inferra.file_lock import held

    taken = threading.Event()

    def run():
        with held(folder, "Another program"):
            taken.set()
            time.sleep(seconds)

    thread = threading.Thread(target=run)
    thread.start()
    assert taken.wait(5)
    return thread


def test_an_app_save_reads_the_file_again_under_the_lock(tmp_path):
    lib = library(tmp_path)
    code = lib.create_project("Plates")
    lib.projects()  # the scan is now cached for a few seconds
    path = tmp_path / "data" / "Plates" / file_name(code)
    raw = json.loads(path.read_text("utf-8"))
    path.write_text(json.dumps({**raw, "note": "Written by another program."}), encoding="utf-8")
    lib.add_files(code, [small_picture(tmp_path / "elsewhere" / "w1.png")])
    saved = json.loads(path.read_text("utf-8"))
    assert saved["note"] == "Written by another program." and len(saved["external"]["images"]) == 1


def test_an_app_save_waits_for_another_programs_lock(tmp_path):
    import time

    lib = library(tmp_path)
    code = lib.create_project("Plates")
    started = time.monotonic()
    thread = holding(tmp_path / "data" / "Plates", 0.3)
    lib.add_files(code, [small_picture(tmp_path / "elsewhere" / "w1.png")])
    assert time.monotonic() - started >= 0.25
    thread.join()
    raw = json.loads((tmp_path / "data" / "Plates" / file_name(code)).read_text("utf-8"))
    assert len(raw["external"]["images"]) == 1


def test_creating_a_project_waits_for_the_data_folder_lock(tmp_path):
    import time

    lib = library(tmp_path)
    started = time.monotonic()
    thread = holding(tmp_path / "data", 0.3)
    code = lib.create_project("Plates")
    assert time.monotonic() - started >= 0.25 and code == "20261206a"
    thread.join()


def test_a_start_with_nothing_to_prepare_creates_no_lock_file(tmp_path):
    from inferra.file_lock import LOCK_NAME
    from inferra.project_file import Project

    (tmp_path / "data" / "Plates").mkdir(parents=True)
    write_project(Project(tmp_path / "data" / "Plates", "20261201a", "Plates"))
    library(tmp_path)
    library(tmp_path)
    assert not list((tmp_path / "data").rglob(LOCK_NAME))


def test_merged_models_keeps_the_persons_order_when_nothing_changed_underneath():
    from inferra.project_actions import merged_models

    got = merged_models(("a", "D:/far/b"), ["a", "b"], ["a", "b"], ["b", "a"], lambda m: {"b": "D:/far/b"}.get(m, m))
    assert got == ("D:/far/b", "a")


def test_merged_models_keeps_a_model_another_program_added():
    from inferra.project_actions import merged_models

    assert merged_models(("a", "b", "D:/far/c"), ["a", "b", "c"], ["a", "b"], ["a"], str.upper) == ("a", "D:/far/c")


def test_merged_models_appends_a_model_the_person_ticked():
    from inferra.project_actions import merged_models

    got = merged_models(("a", "b", "c"), ["a", "b", "c"], ["a", "b"], ["a", "b", "d"], lambda m: f"id:{m}")
    assert got == ("a", "b", "c", "id:d")


def test_merged_models_leaves_out_a_model_removed_underneath():
    from inferra.project_actions import merged_models

    assert merged_models(("a",), ["a"], ["a", "b"], ["a", "b"], str) == ("a",)
