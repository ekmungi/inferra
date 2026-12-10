"""The project command brings up to date the project it made: it changes only what it wrote, keeps what a person
added, follows the export to a new place, and writes nothing when nothing changed."""

import os
import shutil
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

from conftest import small_picture, snapshot, write_model
from handover_kit import change_manifest, make_handover
from inferra.file_lock import LOCK_NAME
from inferra.handover_project import REFERENCE_LABEL
from inferra.project_command import run
from inferra.project_file import SetEntry, as_entry, read_project, write_project

NEW_REVISION = "b" * 64


def command(handover: Path | str, data: Path) -> tuple[int, dict]:
    """Run the project command on a hand-over folder with a data folder, on 9 December 2026."""
    return run([str(handover), "--data", str(data)], clock=lambda: date(2026, 12, 9))


def made(tmp_path, **kit) -> tuple[Path, Path, Path]:
    """A hand-over folder made by the kit and turned into a project: the folder, the data folder and the project's
    folder."""
    handover, data = make_handover(tmp_path, **kit), tmp_path / "data"
    code, answer = command(handover, data)
    assert code == 0 and answer["outcome"] == "created", answer
    return handover, data, Path(answer["folder"])


def person_changes(folder: Path, **fields) -> None:
    """Change the project in folder as a person would through the app: fields replace the project's own."""
    write_project(replace(read_project(folder), **fields))


def new_revision(handover: Path, edit=lambda m: None) -> None:
    """Give the manifest a new revision, after edit has changed it."""
    change_manifest(handover, lambda m: (edit(m), m.update(revision=NEW_REVISION)))


def updated(handover: Path, data: Path) -> dict:
    """Run the command and check that it updated the project; return the answer."""
    code, answer = command(handover, data)
    assert code == 0 and answer["outcome"] == "updated", answer
    return answer


def test_a_second_run_on_an_unchanged_folder_writes_nothing(tmp_path):
    """The same folder and revision: unchanged, the data folder byte for byte the same, no project lock taken."""
    handover, data, folder = made(tmp_path)
    before = snapshot(data)
    code, answer = command(handover, data)
    assert code == 0 and answer["outcome"] == "unchanged" and answer["models"] == ["unet"]
    assert snapshot(data) == before
    assert not (folder / LOCK_NAME).exists()


def test_a_changed_picture_and_revision_update_the_project_and_keep_a_persons_additions(tmp_path):
    """After a picture changed, one left and the revision changed: same code; the person's note, model, folder entry
    and annotation set stay; the pictures follow the manifest."""
    handover, data, folder = made(tmp_path)
    project = read_project(folder)
    model = write_model(tmp_path / "mine" / "extra", {"adapter": "detector.py:Detector"}, "class Detector: pass")
    own_set = SetEntry(as_entry(str(tmp_path / "my-set"), True), "Mine")
    images_folder = as_entry(str(handover / "images"), True)
    person_changes(folder, note="checked by hand", models=(*project.models, str(model)),
                   external=replace(project.external, images=(*project.external.images, images_folder),
                                    annotations=(*project.external.annotations, own_set)))
    small_picture(handover / "images" / "plate-01.png", size=(30, 10))

    def edit(m):
        m["pictures"][0]["size"] = (handover / "images" / "plate-01.png").stat().st_size
        del m["pictures"][2]
        del m["ground_truth"]["files"][2]
    new_revision(handover, edit)
    answer = updated(handover, data)
    after = read_project(folder)
    assert after.id == project.id == answer["project"] and after.note == "checked by hand"
    assert str(model) in after.models and own_set in after.external.annotations
    pictures = [as_entry(str((handover / "images" / f"plate-0{n}.png").resolve()), False) for n in (1, 2)]
    assert list(after.external.images) == [*pictures, images_folder]
    assert after.handover.images == tuple(pictures) and after.handover.revision == NEW_REVISION


def test_a_model_a_person_removed_stays_removed(tmp_path):
    """A model taken out in Project settings stays out while it stays in the export."""
    handover, data, folder = made(tmp_path)
    person_changes(folder, models=())
    new_revision(handover)
    answer = updated(handover, data)
    assert read_project(folder).models == () and answer["models"] == [] and answer["warnings"] == []


def test_a_model_that_left_the_manifest_is_removed(tmp_path):
    """A model the manifest no longer names is taken out of the project and its record."""
    handover, data, folder = made(tmp_path, models=("unet", "yolo"))
    new_revision(handover, lambda m: m["models"].pop())
    answer = updated(handover, data)
    after = read_project(folder)
    assert [Path(m).name for m in after.models] == ["unet"] and answer["models"] == ["unet"]
    assert [model for model, _ in after.handover.models] == ["unet"]


def test_a_model_missing_at_the_first_run_is_added_at_the_next(tmp_path):
    """Left out while its folder is missing; added once the folder is there, with the same revision; then unchanged."""
    handover = make_handover(tmp_path, models=("unet", "yolo"))
    yolo = handover.parent / "models" / "yolo"
    shutil.rmtree(yolo)
    data = tmp_path / "data"
    code, answer = command(handover, data)
    assert code == 0 and answer["models"] == ["unet"] and len(answer["warnings"]) == 1
    write_model(yolo, {"adapter": "detector.py:Detector"}, "class Detector: pass")
    answer = updated(handover, data)
    assert answer["models"] == ["unet", "yolo"] and answer["warnings"] == []
    assert read_project(Path(answer["folder"])).handover.left_out == ()
    assert command(handover, data)[1]["outcome"] == "unchanged"


def test_the_same_export_from_another_path_updates_the_same_project(tmp_path):
    """The exports copied elsewhere: the same project, with every picture, set and model entry at the new place."""
    handover, data, folder = made(tmp_path)
    code = read_project(folder).id
    moved = tmp_path / "elsewhere" / "exports"
    shutil.copytree(tmp_path / "exports", moved)
    answer = updated(moved / "inferra", data)
    after = read_project(folder)
    new_root = moved.resolve()
    assert after.id == code == answer["project"] and Path(answer["folder"]) == folder
    entries = [*after.external.images, *(s.path for s in after.external.annotations), *after.models]
    assert len(entries) == 5 and all(Path(e).resolve().is_relative_to(new_root) for e in entries)
    assert Path(after.handover.folder) == (moved / "inferra").resolve()


def test_the_same_folder_written_differently_is_unchanged(tmp_path, monkeypatch):
    """With a trailing separator, as a relative path, or (on Windows) in other capitals, it is the same folder."""
    handover, data, _ = made(tmp_path)
    monkeypatch.chdir(tmp_path)
    ways = [str(handover) + os.sep, os.path.join("exports", "inferra")]
    if sys.platform == "win32":
        ways.append(str(handover).upper())
    for way in ways:
        code, answer = command(way, data)
        assert (code, answer["outcome"]) == (0, "unchanged"), way


def test_a_renamed_project_folder_is_found_by_its_export_id(tmp_path):
    """A project folder a person renamed in the data folder is found by its export id and updated where it is."""
    handover, data, folder = made(tmp_path)
    renamed = folder.with_name("Plates renamed")
    os.rename(folder, renamed)
    new_revision(handover)
    answer = updated(handover, data)
    assert Path(answer["folder"]) == renamed.resolve()
    assert sorted(p.name for p in data.iterdir() if not p.name.startswith(".")) == ["Plates renamed"]


def test_an_update_past_500_entries_is_refused(tmp_path):
    """The person's 498 files plus three pictures would pass 500: refused with code 2; nothing written or locked."""
    handover, data, folder = made(tmp_path, pictures=2)
    project = read_project(folder)
    own = tuple(as_entry(str(tmp_path / "other" / f"file-{n:03d}.png"), False) for n in range(498))
    person_changes(folder, external=replace(project.external, images=(*project.external.images, *own)))
    make_handover(tmp_path, pictures=3)
    new_revision(handover)
    before = snapshot(tmp_path)
    code, answer = command(handover, data)
    assert code == 2 and answer["ok"] is False and "500" in answer["reason"]
    assert snapshot(tmp_path) == before and not (folder / LOCK_NAME).exists()


def test_a_listed_model_missing_now_stays_listed_with_a_warning(tmp_path):
    """A model the project lists, whose folder is gone now, stays listed and is named in the warnings."""
    handover, data, folder = made(tmp_path)
    listed = read_project(folder).models
    shutil.rmtree(handover.parent / "models" / "unet")
    new_revision(handover)
    answer = updated(handover, data)
    after = read_project(folder)
    assert after.models == listed and after.handover.left_out == ()
    assert len(answer["warnings"]) == 1 and "unet" in answer["warnings"][0]


def test_a_persons_label_for_the_reference_set_is_kept(tmp_path):
    """A person who renamed the reference set keeps that label after an update."""
    handover, data, folder = made(tmp_path)
    project = read_project(folder)
    (reference,) = project.external.annotations
    assert reference.label == REFERENCE_LABEL
    person_changes(folder, external=replace(project.external, annotations=(replace(reference, label="Gold standard"),)))
    new_revision(handover)
    updated(handover, data)
    assert [s.label for s in read_project(folder).external.annotations] == ["Gold standard"]


def test_the_update_resolves_no_path_under_the_projects_lock(tmp_path, monkeypatch):
    """Resolving a path can be slow on a synced drive, and the app's saves wait for the lock, so the plan made under
    the lock reuses the paths resolved just before it: when the file did not change between the two reads, no path
    is resolved while the lock is held."""
    from contextlib import contextmanager

    import inferra.handover_project as handover_project

    handover, data, _ = made(tmp_path, pictures=5)
    new_revision(handover)
    state = {"locked": False, "resolved": 0}
    real_held, real_key = handover_project.held, handover_project.folder_key

    @contextmanager
    def watched(folder, what, wait=10.0):
        with real_held(folder, what, wait):
            state["locked"] = True
            try:
                yield
            finally:
                state["locked"] = False

    def counted(path):
        state["resolved"] += state["locked"]
        return real_key(path)

    monkeypatch.setattr(handover_project, "held", watched)
    monkeypatch.setattr(handover_project, "folder_key", counted)
    updated(handover, data)
    assert state["resolved"] == 0
