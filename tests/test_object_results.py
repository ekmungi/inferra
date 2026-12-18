"""A model's stored objects against a human set across the pictures of a project: sums, mistakes and intervals."""

from __future__ import annotations

import json

import pytest

from handover_kit import change_manifest, make_label_handover
from inferra.object_results import count_interval, rate_intervals
from test_stored_objects import RUN, boxed, object_handover, served

PAIRED, MISSED, EXTRA = boxed(0, 0, 6, 6), boxed(100, 100, 106, 106), boxed(200, 0, 206, 6)


def two_picture_handover(root, truth, answers):
    """object_handover's folder with the same reference and answers on the second picture turned around: what the
    reference holds there is what the model found here, so misses and false finds change places."""
    handover = object_handover(root, truth, answers)
    for folder, marks in (("ground-truth", answers), (f"answers/{RUN}", truth)):
        document = {"picture": "pet-02.png", "marks": marks} | ({"distance": 10} if folder == "ground-truth" else {})
        (handover / folder / "pet-02.marks.json").write_text(json.dumps(document), encoding="utf-8")
    return handover


def scores_of(client, project, **query):
    """The answer of the request for the scores of a project."""
    answer = client.get(f"/api/projects/{project['id']}/object-scores", params=query)
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_the_sums_and_the_mistakes_of_each_picture(tmp_path):
    handover = two_picture_handover(tmp_path, [PAIRED, MISSED], [PAIRED, EXTRA, boxed(300, 0, 306, 6)])
    client, project, _ = served(tmp_path, handover)
    found = scores_of(client, project)
    (one,) = found["answers"]
    assert one["model"] == RUN and one["id"] == project["answers"][0]["id"]
    rows = {p["name"]: (p["marked"], p["found"], p["paired"]) for p in one["pictures"]}
    assert rows == {"pet-01.png": (2, 3, 1), "pet-02.png": (3, 2, 1)}
    total = one["total"]
    assert (total["marked"], total["found"], total["paired"]) == (5, 5, 2)
    assert total["recall"] == total["precision"] == total["f1"] == pytest.approx(0.4)
    assert one["exact"] == 0 and found["distance"] == [10, 10]


def test_the_numbers_are_those_of_the_open_picture(tmp_path):
    client, project, picture = served(tmp_path, two_picture_handover(tmp_path, [PAIRED, MISSED], [PAIRED, EXTRA]))
    shown = picture["answers"][0]["scores"][picture["sets"][0]["id"]]
    for overlap, rows in (("false", shown["rows"]), ("true", shown["overlap"]["rows"])):
        (one,) = scores_of(client, project, overlap=overlap)["answers"]
        here = next(p for p in one["pictures"] if p["name"] == "pet-01.png")
        assert {k: here[k] for k in ("marked", "found", "paired")} == {k: rows[-1][k] for k in ("marked", "found", "paired")}


def test_pairing_by_overlap_falls_back_per_picture_and_is_counted(tmp_path):
    point = {"x": 3, "y": 3, "cls": "cell"}
    client, project, _ = served(tmp_path, object_handover(tmp_path, [PAIRED], [point]))
    found = scores_of(client, project, overlap="true")["answers"][0]
    assert found["total"]["paired"] == 1 and found["by_distance"] == 1


def test_a_wrong_label_is_a_mistake_of_its_picture(tmp_path):
    client, project, _ = served(tmp_path, make_label_handover(tmp_path, truth=("cat", "dog"), answers={RUN: ("cat", "cat")}))
    (one,) = scores_of(client, project)["answers"]
    assert {p["name"]: p["wrong_labels"] for p in one["pictures"]} == {"pet-01.png": 0, "pet-02.png": 1}
    assert one["total"] is None  # no object on either side, so there is nothing to score


def test_an_unknown_set_is_refused_and_a_project_without_people_has_no_scores(tmp_path):
    client, project, _ = served(tmp_path, object_handover(tmp_path, [PAIRED], [PAIRED]))
    path = f"/api/projects/{project['id']}/object-scores"
    assert client.get(path, params={"reference": "nosuchset"}).status_code == 404
    assert client.get("/api/projects/nosuch/object-scores").status_code == 404


def test_the_intervals_never_change_and_hold_the_value():
    counts = [(9, 10, 9), (5, 5, 5), (8, 7, 7), (4, 6, 3)]  # marked, found, paired
    first, again = rate_intervals(counts), rate_intervals(counts)
    assert first == again
    low, high = first["f1"]
    assert 0 < low < 2 * 24 / (26 + 28) < high <= 1


def test_an_interval_needs_two_pictures_and_something_to_divide_by():
    assert rate_intervals([(9, 10, 9)]) == {"precision": None, "recall": None, "f1": None}
    assert rate_intervals([(0, 0, 0), (0, 0, 0)])["f1"] is None
    assert count_interval(0, 0) is None
    low, high = count_interval(59, 60)
    assert low == pytest.approx(0.9114, abs=1e-4) and high == pytest.approx(0.9971, abs=1e-4)
