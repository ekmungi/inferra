"""The project command makes an Inferra project from a hand-over folder, refuses a bad one without writing, and
leaves the server's start as it was."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from conftest import snapshot
from handover_kit import make_handover, write_handover_project
from inferra.file_lock import LOCK_NAME
from inferra.handover_project import BUILD_PREFIX, REFERENCE_LABEL, folder_name
from inferra.handover_record import Handover
from inferra.library import Library
from inferra.project_actions import offered
from inferra.project_command import run
from inferra.project_file import file_name, read_project
from inferra.project_list import data_folders
from test_handover_read import BAD

DAY_CODE = "20261209"


def command(handover: Path, data: Path) -> tuple[int, dict]:
    """Run the project command on a hand-over folder with a data folder, on 9 December 2026."""
    from datetime import date
    return run([str(handover), "--data", str(data)], clock=lambda: date(2026, 12, 9))


def made(tmp_path, **kit) -> tuple[Path, Path, dict]:
    """A hand-over folder made by the kit, turned into a project: the folder, the data folder and the answer."""
    handover, data = make_handover(tmp_path, **kit), tmp_path / "data"
    code, answer = command(handover, data)
    assert code == 0, answer
    return handover, data, answer


def test_a_handover_folder_becomes_a_project(tmp_path):
    """The answer says what was made; the project lists the pictures, the reference set and the model by full
    path, has the app's empty subfolders, and keeps a hand-over record in a format 3 file."""
    handover, data, answer = made(tmp_path)
    folder = (data / "Plaque study plates").resolve()
    assert answer == {"ok": True, "outcome": "created", "project": answer["project"], "name": "Plaque study: plates",
                      "folder": str(folder), "revision": "a" * 64, "pictures": 3, "models": ["unet"], "warnings": []}
    project = read_project(folder)
    assert project.id == answer["project"] and project.id.startswith(DAY_CODE)
    assert json.loads((folder / file_name(project.id)).read_text(encoding="utf-8"))["format"] == 3
    pictures = [(handover / "images" / f"plate-0{n}.png").resolve() for n in (1, 2, 3)]
    assert [Path(e) for e in project.external.images] == pictures
    (reference,) = project.external.annotations
    assert (reference.label, reference.format, reference.shape, reference.classes) == (REFERENCE_LABEL, "marks",
                                                                                       "points", ("plaque",))
    assert Path(reference.path) == (handover / "ground-truth").resolve()
    assert [Path(m) for m in project.models] == [(handover.parent / "models" / "unet").resolve()]
    assert project.internal.images == ("images/",)
    assert [list((folder / sub).iterdir()) for sub in ("images", "annotations")] == [[], []]
    assert project.handover == Handover(folder=str(handover.resolve()), export_id="plaque-study-plates-k3x9q2",
                                        revision="a" * 64, images=project.external.images, annotations=reference.path,
                                        models=(("unet", project.models[0]),), unchecked=(), left_out=())


def test_the_new_project_shows_marks_models_and_seen_states(tmp_path):
    """Through the app: each picture is named after its file, the reference set holds a file for every picture,
    the model is offered, and each picture's case says whether the model saw it."""
    _, data, answer = made(tmp_path)
    library = Library(data, tmp_path / "models", "cpu")
    media = library.media(answer["project"])
    assert sorted(m.name for m in media.values()) == ["plate-01.png", "plate-02.png", "plate-03.png"]
    (reference,) = [s for s in library.listing(answer["project"]).sets if s.entry.label == REFERENCE_LABEL]
    assert set(reference.files) == {"plate-01.png", "plate-02.png", "plate-03.png"}
    assert "unet" in offered(library.project(answer["project"]), library.models())
    assert all(library.case(media_id)["seen"] == {"unet": "not seen"} for media_id in media)


def _two_projects_with_one_export(handover: Path, data: Path) -> None:
    """Two projects in the data folder whose records name the hand-over folder's export."""
    record = Handover(folder=str(handover), export_id="plaque-study-plates-k3x9q2", revision="a" * 64)
    write_handover_project(data / "First", f"{DAY_CODE}a", record)
    write_handover_project(data / "Second", f"{DAY_CODE}b", record)


def _unreadable_project(handover: Path, data: Path) -> None:
    """A project folder in the data folder whose project file is not JSON."""
    (data / "Broken").mkdir(parents=True)
    (data / "Broken" / file_name(f"{DAY_CODE}a")).write_text("{not json", encoding="utf-8")


REFUSED = {**{name: (lambda h, d, edit=edit: edit(h), words) for name, (edit, words) in BAD.items()},
           "missing hand-over folder": (lambda h, d: os.rename(h, h.parent / "gone"), ("not available on this computer",)),
           "two projects with one export": (_two_projects_with_one_export, ("First", "Second")),
           "unreadable project file": (_unreadable_project, ("Broken", "cannot be read"))}


@pytest.mark.parametrize(("prepare", "words"), REFUSED.values(), ids=REFUSED.keys())
def test_every_refusal_writes_deletes_and_locks_nothing(tmp_path, prepare, words):
    """A refused folder exits with code 2 and the reason; nothing under the root is written, deleted or locked."""
    handover, data = make_handover(tmp_path), tmp_path / "data"
    prepare(handover, data)
    before = snapshot(tmp_path)
    code, answer = command(handover, data)
    assert code == 2 and answer["ok"] is False
    assert all(word in answer["reason"] for word in words), answer["reason"]
    assert snapshot(tmp_path) == before
    assert not list(tmp_path.rglob(LOCK_NAME))


def test_a_model_without_model_json_is_left_out_and_named_in_the_warnings(tmp_path):
    """A model folder without model.json is not listed; the warnings name it, and the record keeps it as left out."""
    handover = make_handover(tmp_path, models=("unet", "yolo"))
    (handover.parent / "models" / "unet" / "model.json").unlink()
    code, answer = command(handover, tmp_path / "data")
    assert code == 0 and answer["models"] == ["yolo"]
    assert len(answer["warnings"]) == 1 and "unet" in answer["warnings"][0]
    project = read_project(Path(answer["folder"]))
    assert [Path(m).name for m in project.models] == ["yolo"]
    assert project.handover.left_out == ("unet",)
    assert [model for model, _ in project.handover.models] == ["unet", "yolo"]


def test_a_model_not_packaged_is_listed_as_unchecked(tmp_path):
    """A model the exporter did not check is offered, and the record names it among the unchecked."""
    _, _, answer = made(tmp_path, packaged=False)
    project = read_project(Path(answer["folder"]))
    assert answer["models"] == ["unet"] and len(project.models) == 1
    assert project.handover.unchecked == ("unet",)


@pytest.mark.parametrize(("name", "existing", "folder"), [
    ("Plaque study: plates", [], "Plaque study plates"),
    ("???", [], "plates-k3x9q2"),
    ("Con. study", [], "plates-k3x9q2"),
    ("x" * 60, ["x" * 56], "x" * 56 + " 2"),
    ("Plates", ["PLATES"], "Plates 2"),
    ("Plates", ["plates", "Plates 2"], "Plates 3"),
    ("a\tb  c", [], "a b c"),
])
def test_folder_names(name, existing, folder):
    """A folder is named after the project's name, with what a folder name cannot hold taken out, or after the
    export id; a number is added while a folder of that name exists in any capitals."""
    assert folder_name(name, "plates-k3x9q2", existing) == folder


def test_a_stopped_creation_leaves_a_hidden_folder_removed_after_an_hour(tmp_path):
    """A build folder two hours old is removed at the next run; one just made stays; neither is a project."""
    handover, data = make_handover(tmp_path), tmp_path / "data"
    old, new = data / f"{BUILD_PREFIX}old1", data / f"{BUILD_PREFIX}new1"
    for folder in (old, new):
        (folder / "images").mkdir(parents=True)
    two_hours_ago = time.time() - 2 * 3600
    os.utime(old, (two_hours_ago, two_hours_ago))
    code, _ = command(handover, data)
    assert code == 0 and not old.exists() and new.is_dir()
    assert [f.name for f in data_folders(data)] == ["Plaque study plates"]


def test_nothing_is_written_in_the_handover_or_model_folders(tmp_path):
    """The hand-over folder and the model folders are byte for byte the same after the command."""
    exports = tmp_path / "exports"
    make_handover(tmp_path)
    before = snapshot(exports)
    made_again = command(exports / "inferra", tmp_path / "data")
    assert made_again[0] == 0 and snapshot(exports) == before


def test_inferra_project_does_not_load_the_server(tmp_path):
    """`inferra project` loads neither uvicorn, FastAPI nor the server's code, and exits 2 for a missing folder."""
    script = ("import atexit, sys\n"
              "atexit.register(lambda: print(sorted(m for m in ('uvicorn', 'fastapi', 'inferra.server') if m in sys.modules)))\n"
              f"sys.argv = ['inferra', 'project', {str(tmp_path / 'nowhere')!r}, '--data', {str(tmp_path / 'data')!r}]\n"
              "from inferra.__main__ import main\n"
              "main()\n")
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, timeout=60)
    assert done.returncode == 2, done.stderr
    assert done.stdout.decode("utf-8").strip().splitlines()[-1] == "[]"


def test_wrong_arguments_exit_with_code_1(capsys):
    """No folder, or an option the command does not know, is a wrong use: code 1, not argparse's 2."""
    assert run([])[0] == 1
    assert run(["somewhere", "--bogus"])[0] == 1
    assert "usage" in capsys.readouterr().err


def test_the_answer_is_utf8_json(tmp_path):
    """`python -m inferra project` prints its answer as UTF-8 JSON, whatever the console's code page."""
    handover = make_handover(tmp_path / "étude")
    done = subprocess.run([sys.executable, "-m", "inferra", "project", str(handover), "--data", str(tmp_path / "data")],
                          capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr
    answer = json.loads(done.stdout.decode("utf-8"))
    assert answer["ok"] is True and "étude" in json.dumps(read_project(Path(answer["folder"])).handover.folder,
                                                                 ensure_ascii=False)


def test_inferra_without_arguments_still_starts_the_server(tmp_path, monkeypatch):
    """`inferra` with its usual options still builds the app and hands it to uvicorn."""
    import uvicorn

    from inferra import __main__ as entry
    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: calls.append(options))
    monkeypatch.setattr(sys, "argv", ["inferra", "--no-browser", "--data", str(tmp_path / "data"),
                                      "--models", str(tmp_path / "models")])
    entry.main()
    assert len(calls) == 1 and calls[0]["host"] == "127.0.0.1"
