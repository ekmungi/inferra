"""A format 2 hand-over folder: labels in the ground truth, a model's stored answers, and the project made from them."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from handover_kit import change_manifest, make_handover, make_label_handover
from inferra.handover_project import REFERENCE_LABEL
from inferra.handover_read import Refusal, read_handed, readable_models
from inferra.outputs import LABEL, Output
from inferra.project_command import run
from inferra.project_file import SetEntry, file_name, read_project, write_project

ANIMAL = Output("animal", LABEL, ("dog", "cat"))
RUN = "exp-001-run-001"


def command(handover: Path, data: Path) -> tuple[int, dict]:
    """Run the project command on a hand-over folder with a data folder, on 13 December 2026."""
    return run([str(handover), "--data", str(data)], clock=lambda: date(2026, 12, 13))


def refusal(handover: Path) -> str:
    """Why read_handed refuses the folder."""
    with pytest.raises(Refusal) as caught:
        read_handed(handover)
    return str(caught.value)


# ---- Reading the folder ---------------------------------------------------------------------------------------


def test_a_format_2_folder_gives_its_outputs_and_stored_answers(tmp_path):
    handover = make_label_handover(tmp_path)
    handed = read_handed(handover)
    assert handed.outputs == (ANIMAL,) and handed.classes == () and handed.skipped == ()
    (answers,) = handed.answers
    assert answers.model == RUN and answers.outputs == (ANIMAL,)
    assert answers.folder == (handover / "answers" / RUN).resolve() and len(answers.files) == 4
    (model,) = handed.models
    assert model.id == RUN and model.folder is None and model.packaged is False


def test_a_model_without_a_folder_is_not_tried_and_not_left_out(tmp_path):
    kept, left_out = readable_models(read_handed(make_label_handover(tmp_path)))
    assert kept == () and left_out == {}


def test_a_model_may_have_a_folder_and_stored_answers(tmp_path):
    handed = read_handed(make_label_handover(tmp_path, runnable=(RUN,)))
    assert handed.models[0].folder == (tmp_path / "exports" / "models" / RUN).resolve()
    kept, left_out = readable_models(handed)
    assert [model.id for model in kept] == [RUN] and left_out == {}


def test_a_format_1_folder_reads_as_before(tmp_path):
    handed = read_handed(make_handover(tmp_path))
    assert handed.outputs == () and handed.answers == () and handed.skipped == ()
    assert handed.classes == ("plaque",) and handed.models[0].folder is not None


def test_a_higher_format_is_refused_with_both_numbers(tmp_path):
    handover = make_label_handover(tmp_path)
    change_manifest(handover, lambda m: m.update(folder_format=3))
    assert refusal(handover) == ("this hand-over folder is folder format 3; this Inferra reads folder format 2; "
                                 "update Inferra")


def test_an_output_of_an_unknown_kind_is_skipped_and_named(tmp_path):
    handover = make_label_handover(tmp_path)
    change_manifest(handover, lambda m: m["ground_truth"]["outputs"].append(
        {"name": "tumour", "kind": "hologram", "classes": ["tumour"]}))
    handed = read_handed(handover)
    assert handed.outputs == (ANIMAL,)
    assert handed.skipped == ('the ground truth holds the output "tumour" of the kind hologram, which this Inferra does '
                              "not show",)


@pytest.mark.parametrize("edit, said", [
    (lambda m: m["ground_truth"].update(outputs="animal"), "the manifest's ground_truth: outputs must be a list"),
    (lambda m: m["ground_truth"]["outputs"][0].pop("classes"), "classes must be a list of names"),
    (lambda m: m["models"][0].pop("answers"), 'model "exp-001-run-001" has neither a folder nor stored answers'),
    (lambda m: m["models"][0]["answers"].update(folder="../elsewhere"), "leads outside the hand-over folder"),
    (lambda m: m["models"][0]["answers"].update(folder=""), "folder must be text that is not empty"),
    (lambda m: m["models"][0]["answers"].pop("files"), "has no files"),
    (lambda m: m["models"][0]["answers"]["files"].append({"file": "answers/exp-001-run-001/none.marks.json"}),
     "1 file is missing or of another size: answers/exp-001-run-001/none.marks.json"),
    (lambda m: m["models"][0]["answers"]["files"][0].update(file="ground-truth/pet-01.marks.json"),
     "is not in the model's answers folder"),
    (lambda m: m["models"][0]["answers"].update(outputs=[{"name": "animal", "kind": "label"}]),
     "classes must be a list of names"),
    (lambda m: m["models"][0].update(folder=7), "folder must be text that is not empty, or null"),
    (lambda m: (m.update(format=1), m.update(folder_format=1)),
     "stored answers need manifest format 2"),
])
def test_a_malformed_format_2_manifest_is_refused_with_the_reason(tmp_path, edit, said):
    handover = make_label_handover(tmp_path)
    change_manifest(handover, edit)
    assert said in refusal(handover)


# ---- The project ----------------------------------------------------------------------------------------------


def test_the_project_holds_the_reference_set_with_its_outputs_and_an_answers_set(tmp_path):
    handover, data = make_label_handover(tmp_path), tmp_path / "data"
    code, answer = command(handover, data)
    assert code == 0 and answer["outcome"] == "created" and answer["models"] == [] and answer["warnings"] == []
    assert answer["answers"] == [RUN]
    project = read_project(Path(answer["folder"]))
    reference, stored = project.external.annotations
    assert reference.label == REFERENCE_LABEL and reference.outputs == (ANIMAL,) and reference.answers_of == ""
    assert stored.answers_of == RUN and stored.outputs == (ANIMAL,) and stored.label == f"{RUN} (stored answers)"
    assert Path(stored.path) == (handover / "answers" / RUN).resolve()
    assert project.models == () and project.handover.models == () and project.handover.unchecked == ()
    assert project.handover.answers == ((RUN, stored.path),)
    raw = json.loads((project.folder / file_name(project.id)).read_text(encoding="utf-8"))
    assert raw["format"] == 4


def test_a_project_of_a_format_1_folder_is_still_written_as_format_3(tmp_path):
    code, answer = command(make_handover(tmp_path), tmp_path / "data")
    project = read_project(Path(answer["folder"]))
    raw = json.loads((project.folder / file_name(project.id)).read_text(encoding="utf-8"))
    assert code == 0 and raw["format"] == 3 and "answers" not in answer and "answers" not in raw["handover"]
    assert all("outputs" not in entry and "answers_of" not in entry for entry in raw["external"]["annotations"])


def test_an_unknown_kind_gives_a_warning_and_the_project_is_still_made(tmp_path):
    handover = make_label_handover(tmp_path)
    change_manifest(handover, lambda m: m["ground_truth"]["outputs"].append(
        {"name": "tumour", "kind": "hologram", "classes": ["tumour"]}))
    code, answer = command(handover, tmp_path / "data")
    assert code == 0 and answer["warnings"] == [
        'the ground truth holds the output "tumour" of the kind hologram, which this Inferra does not show']


def test_an_update_replaces_the_answers_sets_it_wrote_and_keeps_a_persons_set(tmp_path):
    handover, data = make_label_handover(tmp_path), tmp_path / "data"
    _, answer = command(handover, data)
    project = read_project(Path(answer["folder"]))
    own = SetEntry(str(tmp_path / "mine"), "Mine")
    write_project(replace(project, external=replace(project.external, annotations=(*project.external.annotations, own))))
    later = make_label_handover(tmp_path, answers={"exp-002-run-001": ("cat", "cat", "dog", "dog")})
    change_manifest(later, lambda m: m.update(revision="b" * 64))
    code, answer = command(later, data)
    assert code == 0 and answer["outcome"] == "updated" and answer["answers"] == ["exp-002-run-001"]
    sets = read_project(Path(answer["folder"])).external.annotations
    assert [(s.label, s.answers_of) for s in sets] == [
        (REFERENCE_LABEL, ""), ("Mine", ""), ("exp-002-run-001 (stored answers)", "exp-002-run-001")]


def test_a_second_run_with_nothing_changed_writes_nothing(tmp_path):
    handover, data = make_label_handover(tmp_path), tmp_path / "data"
    command(handover, data)
    code, answer = command(handover, data)
    assert code == 0 and answer["outcome"] == "unchanged" and answer["answers"] == [RUN]


# ---- The project file -----------------------------------------------------------------------------------------


def test_a_project_file_of_format_5_is_refused_as_newer(tmp_path):
    _, answer = command(make_label_handover(tmp_path), tmp_path / "data")
    project = read_project(Path(answer["folder"]))
    path = project.folder / file_name(project.id)
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "format": 5}), encoding="utf-8")
    assert "was written by a newer Inferra (format 5)" in read_project(project.folder).error


# ---- The contract's second worked example ----------------------------------------------------------------------


def _second_example() -> tuple[dict, str]:
    """The manifest of the contract's second worked example, and the contract's own code that computes a revision."""
    import re

    text = (Path(__file__).parent.parent / "docs" / "export-contract.md").read_text(encoding="utf-8")
    block = re.search(r"### A second worked example.*?```json\n(.*?)\n```", text, re.S)
    code = re.search(r"```python\n(.*?)\n```", text, re.S)
    return json.loads(block.group(1)), code.group(1)


def test_the_second_worked_example_carries_the_revision_the_contract_s_code_gives():
    manifest, code = _second_example()
    names: dict = {}
    exec(code, names)  # the contract's own revision code, from this repository's document
    assert names["revision"](manifest) == manifest["revision"]


def test_the_project_command_accepts_a_folder_built_from_the_second_worked_example(tmp_path):
    from PIL import Image

    manifest, _ = _second_example()
    handover = tmp_path / "artifacts" / "exports" / "inferra"
    for entry in manifest["pictures"]:
        picture = handover / entry["file"]
        picture.parent.mkdir(parents=True, exist_ok=True)
        Image.new("L", (entry["width"], entry["height"]), "gray").save(picture)
        with picture.open("ab") as grown:  # the listed size, made up in the example
            grown.write(b"\0" * (entry["size"] - picture.stat().st_size))
        (handover / entry["case_file"]).write_text(json.dumps({"seen": {RUN: "seen"}}), encoding="utf-8")
    listed = [*manifest["ground_truth"]["files"], *manifest["models"][0]["answers"]["files"]]
    for entry in listed:
        path = handover / entry["file"]
        path.parent.mkdir(parents=True, exist_ok=True)
        marks = {"picture": path.name.replace(".marks.json", ".png"), "marks": [],
                 "labels": {"digit recognition": {"cls": "7"}}}
        path.write_text(json.dumps(marks), encoding="utf-8")
    (handover / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    code, answer = command(handover, tmp_path / "data")
    assert code == 0, answer
    assert (answer["outcome"], answer["name"], answer["pictures"], answer["models"], answer["answers"],
            answer["warnings"]) == ("created", "Digit study", 2, [], ["exp-001-run-003"], [])


# ---- Found by an independent review ---------------------------------------------------------------------------


@pytest.mark.parametrize("edit, said", [
    (lambda m: m["models"][0]["answers"].update(folder="ground-truth"),
     'the answers folder "ground-truth" of model "exp-001-run-001" is not "answers/exp-001-run-001"'),
    (lambda m: m["models"][0]["answers"].update(folder="answers"), 'is not "answers/exp-001-run-001"'),
    (lambda m: m["models"][0].update(packaged=True), "has no folder, so its packaged must be false"),
    (lambda m: m["models"].extend({"id": f"m{n:03d}", "folder": None, "packaged": False, "answers": {
        "folder": f"answers/m{n:03d}", "outputs": [], "files": []}} for n in range(499)),
     "the manifest gives 500 models stored answers; a project holds at most 499"),
])
def test_answers_have_one_fixed_place_and_a_limit(tmp_path, edit, said):
    handover = make_label_handover(tmp_path)
    change_manifest(handover, edit)
    assert said in refusal(handover)


def test_a_set_a_person_put_at_an_answers_folder_becomes_the_answers_set_and_the_record_says_so(tmp_path):
    """The folder is inside the hand-over folder, so it is the exporter's: the first update replaces the set, and
    the record never names answers the project does not list."""
    handover, data = make_label_handover(tmp_path, answers={}), tmp_path / "data"
    _, answer = command(handover, data)
    project = read_project(Path(answer["folder"]))
    own = SetEntry(str(handover / "answers" / RUN) + "/", "Mine")
    write_project(replace(project, external=replace(project.external, annotations=(*project.external.annotations, own))))
    later = make_label_handover(tmp_path)
    change_manifest(later, lambda m: m.update(revision="b" * 64))
    code, answer = command(later, data)
    updated = read_project(Path(answer["folder"]))
    assert code == 0 and answer["answers"] == [RUN]
    assert [(s.label, s.answers_of) for s in updated.external.annotations] == [
        (REFERENCE_LABEL, ""), (f"{RUN} (stored answers)", RUN)]
    assert [model for model, _ in updated.handover.answers] == [RUN]
