"""A model's stored objects: handed over in its answers files, shown and scored without running the model."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from handover_kit import change_manifest, make_label_handover
from inferra.handover_read import Refusal, read_handed
from inferra.project_command import run
from inferra.project_file import read_project
from inferra.server import create_app

RUN = "exp-001-run-001"


def boxed(x0, y0, x1, y1, cls="cell", **more):
    """An object with a box, its centre in the middle."""
    return {"x": (x0 + x1) / 2, "y": (y0 + y1) / 2, "cls": cls, "box": [x0, y0, x1, y1], **more}


def object_handover(root: Path, truth: list[dict], answers: list[dict]) -> Path:
    """A format 2 hand-over folder with two pictures: the first has the reference objects `truth` and the model's
    stored objects `answers`; the second has neither. The model has stored answers and no folder."""
    handover = make_label_handover(root, truth=(None, None), answers={RUN: ("cat", None)})
    marks = {"picture": "pet-01.png", "distance": 10, "marks": truth}
    (handover / "ground-truth" / "pet-01.marks.json").write_text(json.dumps(marks), encoding="utf-8")
    stored = {"picture": "pet-01.png", "marks": answers}
    (handover / "answers" / RUN / "pet-01.marks.json").write_text(json.dumps(stored), encoding="utf-8")

    def edit(manifest: dict) -> None:
        manifest["ground_truth"].update(classes=["cell"], outputs=[])
        manifest["models"][0]["answers"].update(classes=["cell"], outputs=[])

    change_manifest(handover, edit)
    return handover


def served(tmp_path: Path, handover: Path) -> tuple[TestClient, dict, dict]:
    """A client on the project made from the folder, the project, and the first picture's details."""
    data = tmp_path / "data"
    code, answer = run([str(handover), "--data", str(data)], clock=lambda: date(2026, 12, 13))
    assert code == 0, answer
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url="http://127.0.0.1:8800")
    project = next(p for p in client.get("/api/projects").json() if p["id"] == answer["project"])
    media = {m["name"]: m["id"] for m in client.get("/api/media", params={"project": project["id"]}).json()}
    return client, project, client.get(f"/api/media/{media['pet-01.png']}").json()


def test_stored_objects_come_with_the_picture_scored_by_distance_and_by_overlap(tmp_path):
    truth = [boxed(0, 0, 6, 6), boxed(10, 0, 16, 6)]
    answers = [boxed(0, 0, 6, 6, score=0.9), boxed(8, -2, 18, 8, score=0.6)]  # the second far too large
    _, project, picture = served(tmp_path, object_handover(tmp_path, truth, answers))
    assert project["answers"][0]["classes"] == ["cell"]
    (stored,) = picture["answers"]
    assert stored["classes"] == ["cell"] and [o["score"] for o in stored["marks"]] == [0.9, 0.6]
    scores = stored["scores"][picture["sets"][0]["id"]]
    assert scores["rows"][-1]["paired"] == 2 and scores["paired"] == [True, True]
    assert scores["overlap"]["rows"][-1]["paired"] == 1 and scores["overlap"]["paired"] == [True, False]
    assert scores["in_region"] == [0, 1]


def test_stored_answers_without_objects_carry_no_object_scores(tmp_path):
    handover = make_label_handover(tmp_path)
    _, project, picture = served(tmp_path, handover)
    assert project["answers"][0]["classes"] == [] and picture["answers"][0]["marks"] == []
    assert "scores" not in picture["answers"][0]


def test_the_answers_set_keeps_its_object_classes_in_the_project_file(tmp_path):
    handover = object_handover(tmp_path, [boxed(0, 0, 6, 6)], [boxed(0, 0, 6, 6)])
    assert read_handed(handover).answers[0].classes == ("cell",)
    code, answer = run([str(handover), "--data", str(tmp_path / "data")], clock=lambda: date(2026, 12, 13))
    stored = read_project(Path(answer["folder"])).external.annotations[1]
    assert code == 0 and stored.answers_of == RUN and stored.classes == ("cell",)


@pytest.mark.parametrize("classes, said", [("cell", "classes must be a list of text"), ([3], "classes must be a list of text"),
                                           (["c" * 81], "longer than 80 characters")])
def test_malformed_object_classes_of_stored_answers_are_refused(tmp_path, classes, said):
    handover = object_handover(tmp_path, [], [])
    change_manifest(handover, lambda m: m["models"][0]["answers"].update(classes=classes))
    with pytest.raises(Refusal, match=said):
        read_handed(handover)
