"""Tests for `inferra open --model`: the project opens with one model chosen, and a model that cannot be opened is
refused with a reason. The running Inferra is the real app on a free port, as in test_open_command.py."""

import json
import shutil

import pytest

from handover_kit import make_handover
from inferra.open_find import Stopped
from inferra.open_model import model_to_open
from test_open_command import answering, fast, free_port, opening, running  # noqa: F401  (fixtures)

PROJECT = {"name": "Plates", "models": ["unet", "exp-007-run-002-onnx-1a2b"], "problems": []}
MODELS = [{"id": "unet", "available": True, "error": ""}, {"id": "exp-007-run-002-onnx-1a2b", "available": True}]


def test_a_hand_over_folder_opens_with_one_of_its_models(tmp_path, running):
    port, _ = running
    handover = make_handover(tmp_path / "artifacts", models=("unet", "exp-007-run-002-onnx"))
    code, answer, opened = opening(tmp_path, handover, "--model", "EXP-007-run-002-onnx", "--port", port)
    link = f"http://127.0.0.1:{port}/?project={answer['project']}&model=exp-007-run-002-onnx"
    assert (code, answer["outcome"], answer["update"], answer["link"], opened) == (0, "opened", "created", link, [link])
    assert answer["model"] == "exp-007-run-002-onnx" and "answers" not in answer


def test_a_model_the_project_does_not_offer_is_refused_with_the_ones_it_offers(tmp_path, running):
    port, _ = running
    handover = make_handover(tmp_path / "artifacts")
    code, answer, opened = opening(tmp_path, handover, "--model", "other", "--port", port)
    assert (code, answer["outcome"], answer["models"], opened) == (2, "no_model", ["unet"], [])
    assert "other" in answer["reason"] and "unet" in answer["reason"]


def test_a_missing_model_folder_is_named(tmp_path, running):
    port, _ = running
    handover = make_handover(tmp_path / "artifacts")
    made = opening(tmp_path, handover, "--port", port)[1]
    folder = tmp_path / "artifacts" / "exports" / "models" / "unet"
    shutil.rmtree(folder)
    code, answer, _ = opening(tmp_path, made["project"], "--model", "unet", "--port", port)
    assert (code, answer["outcome"], answer["model"]) == (2, "model_not_ready", "unet")
    assert str(folder) in answer["reason"]


def test_a_model_that_cannot_run_says_why(tmp_path, running):
    port, _ = running
    handover = make_handover(tmp_path / "artifacts")
    made = opening(tmp_path, handover, "--port", port)[1]
    (tmp_path / "artifacts" / "exports" / "models" / "unet" / "model.json").write_text("{not json", encoding="utf-8")
    code, answer, _ = opening(tmp_path, made["project"], "--model", "unet", "--port", port)
    assert (code, answer["outcome"]) == (2, "model_not_ready") and "cannot run" in answer["reason"]


def test_an_inferra_whose_page_would_ignore_the_model_is_named(tmp_path):
    with answering(200, json.dumps({"version": "0.12.1", "data": str(tmp_path / "data")})) as port:
        answer = opening(tmp_path, "Plaques", "--model", "unet", "--port", port)[1]
    assert (answer["outcome"], answer["version"]) == ("old_inferra", "0.12.1") and "0.13" in answer["reason"]


def test_a_run_and_a_model_are_not_asked_for_together(tmp_path):
    code, answer, _ = opening(tmp_path, "Plaques", "--model", "unet", "--answers", "unet", "--port", free_port())
    assert (code, answer["outcome"]) == (1, "failed")


def test_a_folder_whose_name_is_taken_is_found_under_the_id_inferra_gave_it():
    assert model_to_open("exp-007-run-002-onnx", PROJECT, MODELS) == "exp-007-run-002-onnx-1a2b"
    assert model_to_open("unet", PROJECT, MODELS) == "unet"
    with pytest.raises(Stopped) as stop:
        model_to_open("exp-007", PROJECT, MODELS)
    assert stop.value.outcome == "no_model"
