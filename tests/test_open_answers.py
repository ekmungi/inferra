"""`inferra open <what> --answers <model id>`: the link that shows one run's stored answers, and every refusal.

The running Inferra is the real app on a free port with temporary folders, as in test_open_command.py.
"""

import json
from pathlib import Path

import pytest

from conftest import snapshot
from handover_kit import change_manifest, make_handover, make_label_handover
from inferra import open_command
from inferra.open_answers import asked_id, shows_answers
from test_open_command import answering, fast, free_port, opening, running  # noqa: F401  (fixtures)

FIRST, SECOND, THIRD = "exp-001-run-001", "exp-001-run-002", "exp-002-run-001"
ANSWERS = {FIRST: ("cat", "dog", "dog", "dog"), SECOND: ("cat", "cat", "dog", "dog")}


def test_a_hand_over_folder_opens_on_the_answers_of_one_run(tmp_path, running):
    port, _ = running
    handover = make_label_handover(tmp_path / "artifacts", answers=ANSWERS)
    code, answer, opened = opening(tmp_path, handover, "--answers", SECOND, "--port", port)
    link = f"http://127.0.0.1:{port}/?project={answer['project']}&answers={SECOND}"
    assert (code, answer["outcome"], answer["link"], opened) == (0, "opened", link, [link])
    assert answer["answers"] == SECOND


def test_a_project_named_by_its_id_opens_on_a_run_and_capitals_do_not_matter(tmp_path, running):
    port, _ = running
    made = opening(tmp_path, make_label_handover(tmp_path / "artifacts", answers=ANSWERS), "--port", port)[1]
    code, answer, _ = opening(tmp_path, made["project"], "--answers", FIRST.upper(), "--port", port, "--link-only")
    assert (code, answer["outcome"]) == (0, "ready") and answer["link"].endswith(f"&answers={FIRST}")


def test_without_the_option_the_link_and_the_answer_stay_as_they_were(tmp_path, running):
    port, _ = running
    answer = opening(tmp_path, make_label_handover(tmp_path / "artifacts"), "--port", port, "--link-only")[1]
    assert answer["link"] == f"http://127.0.0.1:{port}/?project={answer['project']}" and "answers" not in answer


def test_a_run_the_project_does_not_hold_is_refused_with_the_ones_it_holds(tmp_path, running):
    port, _ = running
    handover = make_label_handover(tmp_path / "artifacts", answers=ANSWERS)
    code, answer, opened = opening(tmp_path, handover, "--answers", THIRD, "--port", port)
    assert (code, answer["outcome"], answer["answers"], opened) == (2, "no_answers", [FIRST, SECOND], [])
    assert THIRD in answer["reason"] and "Pets" in answer["reason"]
    code, answer, _ = opening(tmp_path, "Plaques", "--answers", FIRST, "--port", port)
    assert (code, answer["outcome"], answer["answers"]) == (2, "no_answers", [])


def test_an_unknown_run_is_refused_before_inferra_is_started(tmp_path, monkeypatch):
    monkeypatch.setattr(open_command, "start", lambda command: pytest.fail("started"))
    handover = make_label_handover(tmp_path / "artifacts")
    answer = opening(tmp_path, handover, "--answers", THIRD, "--port", free_port(), "--data", tmp_path / "data")[1]
    assert answer["outcome"] == "no_answers"


def test_a_run_added_to_the_export_a_moment_ago_opens_too(tmp_path, running):
    port, _ = running
    handover = make_label_handover(tmp_path / "artifacts", answers={FIRST: ANSWERS[FIRST]})
    opening(tmp_path, handover, "--answers", FIRST, "--port", port)
    make_label_handover(tmp_path / "artifacts", answers=ANSWERS)
    change_manifest(handover, lambda m: m.update(revision="b" * 64))
    code, answer, _ = opening(tmp_path, handover, "--answers", SECOND, "--port", port)
    assert (code, answer["update"], answer["answers"]) == (0, "updated", SECOND)


@pytest.mark.parametrize("version", ["0.5.0", "0.8.0"])
def test_a_running_inferra_that_would_show_other_runs_is_named(tmp_path, version):
    data = tmp_path / "data"
    with answering(200, json.dumps({"version": version, "data": str(data)})) as port:
        handover = make_label_handover(tmp_path / "artifacts")
        before = snapshot(tmp_path)
        code, answer, opened = opening(tmp_path, handover, "--answers", FIRST, "--port", port)
    assert (code, answer["outcome"], answer["version"], opened) == (2, "old_inferra", version, [])
    assert "0.9" in answer["reason"] and not data.exists()
    assert set(snapshot(tmp_path)) - set(before) <= {f"inferra-open-{port}.lock"}


def test_a_project_on_the_running_copys_own_folder_is_checked_too(tmp_path, running):
    port, _ = running
    code, answer, _ = opening(tmp_path, "Colonies", "--answers", FIRST, "--port", port, "--data", tmp_path / "other")
    assert (code, answer["outcome"]) == (2, "no_answers")


@pytest.mark.parametrize("given", ["", "  "])
def test_an_empty_run_is_a_wrong_argument(tmp_path, given):
    code, answer, _ = opening(tmp_path, "Plaques", "--answers", given, "--port", free_port())
    assert (code, answer["outcome"]) == (1, "failed") and "--answers" in answer["reason"]


def test_an_export_without_stored_answers_refuses_the_run(tmp_path, running):
    port, _ = running
    answer = opening(tmp_path, make_handover(tmp_path / "artifacts"), "--answers", "unet", "--port", port)[1]
    assert (answer["outcome"], answer["answers"]) == ("no_answers", [])


@pytest.mark.parametrize(("version", "shows"), [
    ("0.9.0", True), ("0.10.1", True), ("1.0", True), ("0.9.0rc1", True), ("0.8.12", False), ("0.5", False),
    ("later", False), ("", False)])
def test_the_versions_whose_page_reads_the_run(version, shows):
    assert shows_answers(version) is shows


def test_an_id_is_read_in_lowercase_without_spaces():
    assert asked_id(" Exp-001-Run-001 ") == FIRST
    with pytest.raises(ValueError):
        asked_id(" ")


def test_the_contract_names_the_option_and_its_outcome():
    text = (Path(__file__).parents[1] / "docs" / "export-contract.md").read_text(encoding="utf-8")
    assert "--answers <model id>" in text and "`no_answers`" in text and "&answers=" in text
