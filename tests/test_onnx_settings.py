"""The built-in ONNX runner's settings: the "onnx" block of model.json, read and checked with reasons.

These tests need no network and no onnxruntime: they read model.json files only.
"""

import pytest

from conftest import write_model
from inferra.onnx import ADAPTER, read_settings
from inferra.plugins import list_models, load_detector, read_spec

# Peaks in channel 0, each sized from the area map in channel 1
AREA = {"class": "spot", "channel": 0, "decoding": "centre_map", "threshold": 0.5, "area_channel": 1}


def settings_card(**onnx) -> dict:
    """A model.json for the runner with the given settings in its "onnx" block."""
    block = {"file": "net.onnx", "decode": [{"class": "spot", "channel": 0, "decoding": "centre_map"}], **onnx}
    return {"adapter": ADAPTER, "classes": ["spot"], "onnx": block}


def test_the_settings_are_read_with_defaults(tmp_path):
    settings = read_settings(settings_card(), tmp_path, ("spot",))
    assert (settings.file, settings.scale, settings.patch, settings.overlap) == ("net.onnx", 1.0, None, 0)
    assert (settings.channels, settings.pixels, settings.mean, settings.std) == ("rgb", "0-1", (0.0,) * 3, (1.0,) * 3)
    assert (settings.pad_multiple, settings.pad_mode, settings.output) == (1, "reflect", None)
    decoder = settings.decode[0]
    assert (decoder.cls, decoder.activation, decoder.threshold, decoder.min_distance, decoder.min_area) == ("spot", "none", 0.5, 1, 1)
    assert (decoder.area_channel, decoder.box) == (None, "pixels")
    sized = read_settings(settings_card(decode=[{**AREA, "activation": "sigmoid"}]), tmp_path, ("spot",)).decode[0]
    assert (sized.area_channel, sized.area_activation, sized.area_threshold) == (1, "sigmoid", 0.5)


BAD_SETTINGS = [
    ({"file": "../net.onnx"}, "inside the model folder"),
    ({"file": "net.pt"}, "an .onnx file"),
    ({"scale": 0}, "onnx.scale"),
    ({"patch": 16, "overlap": 16}, "onnx.overlap"),
    ({"overlap": 8}, "onnx.overlap"),
    ({"patch": 48, "pad_multiple": 32}, "multiple of onnx.pad_multiple"),
    ({"mean": [0, 0]}, "onnx.mean"),
    ({"std": [1, 0, 1]}, "onnx.std"),
    ({"pixels": "0-100"}, "onnx.pixels"),
    ({"channels": "rgba"}, "onnx.channels"),
    ({"pad_mode": "wrap"}, "onnx.pad_mode"),
    ({"pach": 32}, "unknown setting onnx.pach"),
    ({"decode": []}, "onnx.decode"),
    ({"decode": [{"class": "spt", "channel": 0, "decoding": "centre_map"}]}, "not one of the model's classes"),
    ({"decode": [{"class": "spot", "channel": 0, "decoding": "boxes"}]}, "centre_map"),
    ({"decode": [{"class": "spot", "channel": 0, "decoding": "mask", "activation": "relu"}]}, "activation"),
    ({"decode": [{"class": "spot", "channel": 0, "decoding": "mask", "activation": "sigmoid", "threshold": 1.5}]}, "threshold"),
    ({"decode": [{"class": "spot", "channel": 0, "decoding": "centre_map", "min_distance": 0}]}, "min_distance"),
    ({"decode": [{"class": "spot", "channel": -1, "decoding": "centre_map"}]}, "channel"),
    ({"decode": [{"class": "spot", "channel": 0, "decoding": "mask", "min_ara": 5}]}, "unknown setting"),
    ({"decode": [{**AREA, "area_channel": -1}]}, "area_channel"),
    ({"decode": [{**AREA, "area_activation": "relu"}]}, "area_activation"),
    ({"decode": [{**AREA, "area_activation": "sigmoid", "area_threshold": 1.5}]}, "area_threshold must"),
    ({"decode": [{"class": "spot", "channel": 0, "decoding": "centre_map", "area_threshold": 0.3}]}, "area_threshold needs"),
    ({"decode": [{"class": "spot", "channel": 0, "decoding": "mask", "area_channel": 1}]}, "unknown setting"),
    ({"decode": [{"class": "spot", "channel": 0, "decoding": "mask", "box": "oval"}]}, "box"),
    ({"decode": [{"class": "spot", "channel": 0, "decoding": "centre_map", "box": "circle"}]}, "unknown setting"),
]


@pytest.mark.parametrize(("change", "reason"), BAD_SETTINGS, ids=[reason for _, reason in BAD_SETTINGS])
def test_bad_settings_are_refused_with_a_reason(tmp_path, change, reason):
    with pytest.raises(ValueError, match=reason):
        read_settings(settings_card(**change), tmp_path, ("spot",))


def test_bad_settings_make_the_folder_listed_as_not_usable(tmp_path):
    write_model(tmp_path / "bad", settings_card(scale=-1))
    spec = next(s for s in list_models(tmp_path) if s.id == "bad")
    assert not spec.available and "onnx.scale" in spec.error


def test_a_missing_network_file_makes_the_model_unavailable_with_the_reason(tmp_path):
    spec = read_spec("net", write_model(tmp_path / "net", settings_card()))
    assert not spec.available and "net.onnx is not in the model folder" in spec.error
    with pytest.raises(RuntimeError, match="net.onnx"):
        load_detector(spec, "cpu")


def test_without_onnxruntime_the_model_says_how_to_install_it(tmp_path, monkeypatch):
    import inferra.onnx.settings as settings_module

    monkeypatch.setattr(settings_module, "runtime_installed", lambda: False)
    folder = write_model(tmp_path / "net", settings_card())
    (folder / "net.onnx").write_bytes(b"")
    spec = read_spec("net", folder)
    assert not spec.available and "uv sync --extra onnx" in spec.error


def test_an_unknown_built_in_adapter_is_refused(tmp_path):
    with pytest.raises(ValueError, match=ADAPTER):
        read_spec("net", write_model(tmp_path / "net", {"adapter": "builtin:tflite"}))
