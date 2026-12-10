"""The project command and a running Inferra write at the same moment: neither loses the other's change, and two
new projects never share a code. The command runs as its own program, as it does beside a running Inferra."""

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from conftest import write_model
from fastapi.testclient import TestClient
from handover_kit import change_manifest, make_handover
from inferra.file_lock import held
from inferra.project_command import run
from inferra.project_file import read_project
from inferra.server import create_app

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1"
ROUNDS = 10


def child(handover: Path, data: Path) -> subprocess.Popen:
    """Start `python -m inferra project` on the hand-over folder as a separate program."""
    return subprocess.Popen([sys.executable, "-m", "inferra", "project", str(handover), "--data", str(data)],
                            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def answer_of(started: subprocess.Popen) -> dict:
    """Wait for the program and return its one-line answer; it must have succeeded."""
    out, err = started.communicate(timeout=60)
    assert started.returncode == 0, err.decode("utf-8", "replace")
    return json.loads(out)


def program_time(handover: Path, data: Path) -> float:
    """How long one unchanged run of the program takes on this computer."""
    begun = time.monotonic()
    answer_of(child(handover, data))
    return time.monotonic() - begun


def both_waiting(folder: Path, handover: Path, data: Path, action, spread: float) -> dict:
    """Make the program and the app write at the same moment: hold the lock in folder, start the program, and once
    it waits for the lock start action, the app's write, which waits too; then let go, so the two take the lock one
    right after the other in an order neither controls. Returns the program's answer."""
    with held(folder, "the test"):
        started = child(handover, data)
        time.sleep(min(8.0, spread * 1.5 + 0.5))  # by now the program has read the project and waits for the lock
        app = threading.Thread(target=action)
        app.start()
        time.sleep(0.3)  # the app's write now waits for the lock as well
        assert started.poll() is None, "the program finished without waiting for the lock"
    answer = answer_of(started)
    app.join(timeout=60)
    return answer


def add_model(handover: Path, number: int) -> str:
    """Add a model folder to the export and give the manifest a new revision; returns the model's id."""
    model = f"extra{number}"
    write_model(handover.parent / "models" / model, {"adapter": "detector.py:Detector", "classes": ["plaque"]},
                "class Detector: pass")
    change_manifest(handover, lambda m: m.update(
        revision=f"{number + 1:064x}",
        models=[*m["models"], {"id": model, "folder": f"../models/{model}", "packaged": True, "seen": "not seen",
                               "run_id": None, "revision": "e" * 64}]))
    return model


def test_the_command_and_a_settings_save_at_the_same_moment_both_keep_their_changes(tmp_path):
    handover, data = make_handover(tmp_path), tmp_path / "data"
    code, made = run([str(handover), "--data", str(data)])
    assert code == 0, made
    folder = Path(made["folder"])
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    spread = program_time(handover, data)
    for number in range(ROUNDS):
        model = add_model(handover, number)
        listed = next(p for p in client.get("/api/projects").json() if p["id"] == made["project"])
        note, saves = f"Note from round {number}", []
        answer = both_waiting(folder, handover, data, lambda: saves.append(client.post(
            "/api/projects/settings", json={"project": made["project"], "name": listed["name"], "note": note,
                                            "models": listed["models"], "shown_models": listed["models"]})), spread)
        assert answer["outcome"] == "updated" and saves[0].status_code == 200, (answer, saves[0].text)
        project = read_project(folder)
        assert project.note == note, f"round {number}: the app's note was lost"
        assert any(Path(entry).name == model for entry in project.models), f"round {number}: {model} was lost"


def test_a_project_created_in_the_app_while_the_command_creates_one_gets_another_code(tmp_path):
    spread = program_time(make_handover(tmp_path / "timing"), tmp_path / "timing" / "data")
    for number in range(ROUNDS):
        place = tmp_path / f"round-{number}"
        handover, data = make_handover(place), place / "data"
        data.mkdir()
        client = TestClient(create_app(data, place / "models", device="cpu"), base_url=BASE_URL)
        made = []
        answer = both_waiting(data, handover, data, lambda: made.append(
            client.post("/api/projects", json={"name": f"App project {number}"})), spread)
        assert made[0].status_code == 200, made[0].text
        assert answer["outcome"] == "created" and answer["project"] != made[0].json()["id"], (answer, made[0].json())


def test_two_runs_on_one_export_at_the_same_moment_make_one_project(tmp_path):
    """Both runs find no project before the data folder's lock; the one that takes the lock second finds the first
    one's project under it and answers for that project, so the export never gets a second project."""
    handover, data = make_handover(tmp_path), tmp_path / "data"
    data.mkdir()
    answers = []
    with held(data, "the test"):
        runs = [threading.Thread(target=lambda: answers.append(run([str(handover), "--data", str(data)])))
                for _ in range(2)]
        for one in runs:
            one.start()
        time.sleep(1.5)  # both runs have looked for the project and now wait for the data folder's lock
    for one in runs:
        one.join(timeout=60)
    assert sorted(code for code, _ in answers) == [0, 0], answers
    assert sorted(answer["outcome"] for _, answer in answers) == ["created", "unchanged"], answers
    assert answers[0][1]["project"] == answers[1][1]["project"]
    assert [f.name for f in data.iterdir() if f.is_dir()] == ["Plaque study plates"]
