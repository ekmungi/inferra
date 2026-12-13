"""The built-in ONNX runner reading areas: the class whose output channel is highest at each pixel."""

import numpy as np
import pytest

from conftest import write_model
from inferra.onnx import ADAPTER
from inferra.onnx.settings import read_settings
from inferra.plugins import load_detector, read_spec
from test_onnx_model import colour_network, needs_runtime

COLOURS = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]  # output channel 0 is red, 1 green, 2 blue
TISSUE = {"name": "tissue", "kind": "areas", "classes": ["tumour", "stroma"]}


def card(areas, decode=None, **more) -> dict:
    """A format 2 card for the built-in runner with an areas output and the given areas setting."""
    onnx = {"file": "net.onnx", "areas": areas, **({"decode": decode} if decode is not None else {})}
    return {"format": 2, "adapter": ADAPTER, "classes": ["spot"], "outputs": [TISSUE], "onnx": onnx, **more}


def folder(tmp_path, found: dict):
    """A model folder with the card and a network that copies each colour into its own output channel."""
    made = write_model(tmp_path / "net", found)
    colour_network(made / "net.onnx", COLOURS)
    return made


def test_the_areas_setting_is_checked_against_the_cards_areas_output(tmp_path):
    good = card({"output": "tissue", "channels": [1, 2], "none_channel": 0})
    settings = read_settings(good, tmp_path, ("spot",))
    assert (settings.areas.output, settings.areas.channels, settings.areas.none_channel) == ("tissue", (1, 2), 0)
    assert settings.decode == ()  # a network that gives only areas needs no decode
    for areas, said in ((["tissue"], "must be a JSON object"), ({"output": "other", "channels": [1, 2]}, "must name an output"),
                        ({"output": "tissue", "channels": [1]}, "one different output channel"),
                        ({"output": "tissue", "channels": [1, 1]}, "one different output channel"),
                        ({"output": "tissue", "channels": [1, 2], "none_channel": 2}, "is also one of"),
                        ({"output": "tissue", "channels": [1, 2], "smooth": True}, "smooth")):
        with pytest.raises(ValueError, match=said):
            read_settings(card(areas), tmp_path, ("spot",))
    with pytest.raises(ValueError, match="must name an output"):  # outputs are read only in a format 2 card
        read_settings({**good, "format": 1}, tmp_path, ("spot",))
    with pytest.raises(ValueError, match="onnx.decode must list"):
        read_settings({"adapter": ADAPTER, "onnx": {"file": "net.onnx"}}, tmp_path, ("spot",))


@needs_runtime
def test_each_pixel_gets_the_class_whose_channel_is_highest_and_none_where_the_none_channel_wins(tmp_path):
    image = np.zeros((4, 6, 3), np.uint8)
    image[:, :2] = (255, 0, 0)  # red: the none channel
    image[:, 2:4] = (0, 255, 0)  # green: tumour
    image[:, 4:] = (0, 0, 255)  # blue: stroma
    made = folder(tmp_path, card({"output": "tissue", "channels": [1, 2], "none_channel": 0}))
    spec = read_spec("net", made)
    assert spec.available and [o.kind for o in spec.outputs] == ["areas"]
    found = load_detector(spec, "cpu").detect(image)
    assert found["objects"] == [] and found["areas"]["tissue"].tolist() == [[0, 0, 1, 1, 2, 2]] * 4


@needs_runtime
def test_without_a_none_channel_every_pixel_has_a_class_and_objects_are_still_found(tmp_path):
    image = np.zeros((4, 6, 3), np.uint8)
    image[:, 3:] = (0, 0, 255)
    image[1, 1] = (255, 0, 0)
    decode = [{"class": "spot", "channel": 0, "decoding": "centre_map", "threshold": 0.5}]
    made = folder(tmp_path, card({"output": "tissue", "channels": [1, 2]}, decode))
    found = load_detector(read_spec("net", made), "cpu").detect(image)
    assert found["areas"]["tissue"].tolist() == [[1, 1, 1, 2, 2, 2]] * 4  # a tie takes the first class
    assert [(o["x"], o["y"], o["cls"]) for o in found["objects"]] == [(1.0, 1.0, "spot")]


@needs_runtime
def test_a_channel_the_network_does_not_have_fails_the_run_with_the_reason(tmp_path):
    made = folder(tmp_path, card({"output": "tissue", "channels": [1, 7]}))
    with pytest.raises(ValueError, match="names channel 7, but the network's output has 3 channels"):
        load_detector(read_spec("net", made), "cpu").detect(np.zeros((4, 6, 3), np.uint8))


def test_an_areas_setting_without_an_output_name_or_for_an_output_without_classes_says_what_is_wrong(tmp_path):
    """Found by an independent review: both gave a message that named nothing a person could act on."""
    nameless = {**card({"channels": [1, 2]}), "outputs": [{"kind": "areas", "classes": ["a", "b"]}]}
    with pytest.raises(ValueError, match="onnx.areas.output must name an output"):
        read_settings(nameless, tmp_path, ("spot",))
    empty = {**card({"output": "tissue", "channels": []}), "outputs": [{"name": "tissue", "kind": "areas", "classes": []}]}
    with pytest.raises(ValueError, match="the output needs at least one class"):
        read_settings(empty, tmp_path, ("spot",))
