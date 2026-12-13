"""What the server answers for a project with picture labels and a model's stored answers."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from handover_kit import make_handover, make_label_handover
from inferra.project_command import run
from inferra.server import create_app

RUN = "exp-001-run-001"
ANIMAL = {"name": "animal", "kind": "label", "classes": ["dog", "cat"]}


def served(tmp_path: Path, handover: Path) -> tuple[TestClient, dict]:
    """A client on a data folder that holds the project made from the hand-over folder, and that project."""
    data = tmp_path / "data"
    code, answer = run([str(handover), "--data", str(data)], clock=lambda: date(2026, 12, 13))
    assert code == 0, answer
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url="http://127.0.0.1:8800")
    project = next(p for p in client.get("/api/projects").json() if p["id"] == answer["project"])
    return client, project


def media_by_name(client: TestClient, project: dict) -> dict[str, str]:
    """{picture name: media id} of the project."""
    return {m["name"]: m["id"] for m in client.get("/api/media", params={"project": project["id"]}).json()}


@pytest.fixture
def pets(tmp_path):
    """Four pictures, the reference cat, cat, dog, dog, and one run that answered cat, dog, dog, dog."""
    return served(tmp_path, make_label_handover(tmp_path))


def test_the_project_lists_its_human_sets_and_its_stored_answers_apart(pets):
    _, project = pets
    (reference,) = project["sets"]
    assert reference["label"] == "Reference standard" and reference["outputs"] == [ANIMAL]
    (stored,) = project["answers"]
    assert stored == {"id": stored["id"], "model": RUN, "label": f"{RUN} (stored answers)", "outputs": [ANIMAL],
                      "classes": []}
    assert stored["id"] != reference["id"] and project["models"] == []


def test_a_picture_gives_its_reference_label_and_its_stored_answer(pets):
    client, project = pets
    info = client.get(f"/api/media/{media_by_name(client, project)['pet-02.png']}").json()
    (reference,) = info["sets"]
    assert reference["labels"] == {"animal": {"cls": "cat"}} and reference["marks"] == []
    (stored,) = info["answers"]
    assert stored["model"] == RUN and stored["id"] == project["answers"][0]["id"]
    assert stored["labels"] == {"animal": {"cls": "dog", "score": 0.89, "scores": {"dog": 0.89}}}


def test_a_picture_with_labels_counts_as_annotated_and_stored_answers_alone_do_not(tmp_path):
    client, project = served(tmp_path, make_label_handover(tmp_path, truth=("cat", None, "dog", "dog")))
    listed = {m["name"]: m["marked"] for m in client.get("/api/media", params={"project": project["id"]}).json()}
    assert listed["pet-01.png"] is True and listed["pet-02.png"] is True  # the reference file is there, without a label
    info = client.get(f"/api/media/{media_by_name(client, project)['pet-02.png']}").json()
    assert info["sets"][0]["labels"] == {} and info["answers"][0]["labels"]["animal"]["cls"] == "dog"


def test_the_table_across_the_projects_pictures(pets):
    client, project = pets
    found = client.get(f"/api/projects/{project['id']}/label-table",
                       params={"answers": project["answers"][0]["id"]}).json()
    assert found["output"] == "animal" and found["model"] == RUN
    assert found["reference"] == {"id": project["sets"][0]["id"], "label": "Reference standard"}
    assert (found["pictures"], found["compared"], found["correct"], found["accuracy"]) == (4, 4, 3, 0.75)
    assert found["classes"] == ["dog", "cat"] and found["counts"] == [[2, 0], [1, 1]]
    ids = media_by_name(client, project)
    assert found["rows"][0] == {"media": ids["pet-02.png"], "name": "pet-02.png", "reference": "cat", "answer": "dog",
                                "score": 0.89, "correct": False}


def test_the_table_counts_pictures_without_a_reference_or_without_an_answer(tmp_path):
    handover = make_label_handover(tmp_path, truth=("cat", None, "dog", "dog"),
                                   answers={RUN: ("cat", "dog", None, "dog")})
    client, project = served(tmp_path, handover)
    found = client.get(f"/api/projects/{project['id']}/label-table",
                       params={"answers": project["answers"][0]["id"], "output": "animal"}).json()
    assert (found["pictures"], found["with_reference"], found["with_answer"], found["compared"]) == (4, 3, 3, 2)
    assert found["correct"] == 2 and found["accuracy"] == 1.0


@pytest.mark.parametrize("params, status, said", [
    ({"answers": "000000000000"}, 404, "no such stored answers"),
    ({"answers": "REFERENCE"}, 404, "no such stored answers"),
    ({"answers": "ANSWERS", "reference": "000000000000"}, 404, "no such annotation set"),
    ({"answers": "ANSWERS", "reference": "ANSWERS"}, 404, "no such annotation set"),
    ({"answers": "ANSWERS", "output": "colour"}, 404, "no label called"),
    ({}, 422, ""),
    ({"answers": "x" * 41}, 422, ""),
])
def test_the_table_refuses_what_it_cannot_answer(pets, params, status, said):
    client, project = pets
    ids = {"REFERENCE": project["sets"][0]["id"], "ANSWERS": project["answers"][0]["id"]}
    answer = client.get(f"/api/projects/{project['id']}/label-table",
                        params={key: ids.get(value, value) for key, value in params.items()})
    assert answer.status_code == status and said in answer.text


def test_an_unknown_project_has_no_table(pets):
    client, project = pets
    answer = client.get("/api/projects/20000101a/label-table", params={"answers": project["answers"][0]["id"]})
    assert answer.status_code == 404


def test_a_project_without_labels_answers_as_before(tmp_path):
    client, project = served(tmp_path, make_handover(tmp_path))
    assert project["answers"] == [] and project["sets"][0]["outputs"] == []
    info = client.get(f"/api/media/{media_by_name(client, project)['plate-01.png']}").json()
    assert info["answers"] == [] and info["sets"][0]["labels"] == {} and len(info["sets"][0]["marks"]) == 1


# ---- Found by an independent review ---------------------------------------------------------------------------


def test_the_page_loads_the_label_scripts_before_the_scripts_that_use_them(pets):
    client, _ = pets
    html = client.get("/").text
    order = [html.index(f'/static/{name}.js"') for name in
             ("sets", "labels", "tables", "cards", "label-cards", "pane", "app", "results-window", "runs")]
    assert order == sorted(order) and 'id="results-window"' in html
