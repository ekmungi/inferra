"""Case files read what each model used a picture for, and a hand-over record matches their keys to the ids
Inferra gives the model folders."""

import json
from dataclasses import replace

from conftest import write_model
from inferra.case_keys import key_map, translated
from inferra.handover_record import Handover
from inferra.library import read_case
from inferra.plugins import list_models
from inferra.project_file import Project

CARD, CODE = {"adapter": "detector.py:Detector"}, "class Detector: pass"


def test_read_case_keeps_used_as_like_seen(tmp_path):
    """used_as is read as seen is: keys in lowercase and cut to 80 characters, unknown wordings dropped, and a
    used_as that is not an object read as none."""
    path = tmp_path / "plate.case.json"
    path.write_text(json.dumps({"note": "n", "seen": {"UNet": "seen", "x" * 90: "not seen", "odd": "maybe"},
                                "used_as": {"UNet": "training", "x" * 90: "test", "odd": "tuning",
                                            "both": "training or validation", "val": "validation"}}), encoding="utf-8")
    case = read_case(path)
    assert case["seen"] == {"unet": "seen", "x" * 80: "not seen"}
    assert case["used_as"] == {"unet": "training", "x" * 80: "test", "both": "training or validation",
                               "val": "validation"}
    path.write_text(json.dumps({"seen": {"unet": "seen"}, "used_as": ["test"]}), encoding="utf-8")
    assert read_case(path) == {"note": "", "seen": {"unet": "seen"}, "used_as": {}}


def test_translated_renames_seen_and_used_as_keys_and_returns_a_new_case():
    """Keys the map names take Inferra's ids; other keys stay; the case given is not changed."""
    case = {"note": "n", "seen": {"unet": "seen", "own": "not seen"}, "used_as": {"unet": "training"}}
    out = translated(case, {"unet": "unet-ab12"})
    assert out == {"note": "n", "seen": {"unet-ab12": "seen", "own": "not seen"}, "used_as": {"unet-ab12": "training"}}
    assert case == {"note": "n", "seen": {"unet": "seen", "own": "not seen"}, "used_as": {"unet": "training"}}


def test_key_map_follows_the_record_to_the_folder_inferra_lists(tmp_path):
    """A recorded model whose folder name is taken by the models folder's own model maps to its suffixed id; a
    project without a record maps nothing."""
    exported = write_model(tmp_path / "exports" / "models" / "unet", CARD, CODE)
    write_model(tmp_path / "models" / "unet", CARD, CODE)
    specs = list_models(tmp_path / "models", [exported])
    (suffixed,) = [s.id for s in specs if s.folder.resolve() == exported.resolve()]
    record = Handover(folder=str(tmp_path), export_id="plates", revision="a" * 64, models=(("UNet", str(exported)),))
    project = Project(tmp_path / "project", "20261209a", "Plates", handover=record)
    assert suffixed.startswith("unet-") and key_map(project, specs) == {"unet": suffixed}
    assert key_map(replace(project, handover=None), specs) == {}


def test_the_key_of_a_recorded_model_inferra_does_not_list_is_dropped(tmp_path):
    """A recorded model whose folder Inferra does not list, such as one left out or removed, loses its keys, so a
    model of the same name from the models folder never shows the exported model's set."""
    local = write_model(tmp_path / "models" / "unet", CARD, CODE)
    specs = list_models(tmp_path / "models")
    record = Handover(folder=str(tmp_path), export_id="plates", revision="a" * 64,
                      models=(("unet", str(tmp_path / "gone")),))
    keys = key_map(Project(tmp_path, "20261209a", "Plates", handover=record), specs)
    assert [s.id for s in specs if s.folder.resolve() == local.resolve()] == ["unet"]
    case = {"note": "n", "seen": {"unet": "not seen", "own": "seen"}, "used_as": {"unet": "test"}}
    assert translated(case, keys) == {"note": "n", "seen": {"own": "seen"}, "used_as": {}}
