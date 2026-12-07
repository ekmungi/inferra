"""The built-in ONNX runner: a model folder with model.json and an .onnx file, and no Python file.

The tests build tiny networks themselves: a small writer below encodes an ONNX file directly, so the
tests need only the `onnx` extra (onnxruntime and scipy), and they are skipped when it is not installed.
"""

import math

import numpy as np
import pytest

from conftest import write_model
from inferra.onnx import ADAPTER, providers, runtime_installed
from inferra.onnx.pixels import resize_area
from inferra.outlines import outline_box
from inferra.plugins import list_models, load_detector, read_spec
from inferra.tiling import Cancelled

needs_runtime = pytest.mark.skipif(not runtime_installed(), reason="the onnx extra is not installed (uv sync --extra onnx)")

RED, GREEN, BLUE = [[1, 0, 0]], [[0, 1, 0]], [[0, 0, 1]]
# Peaks in channel 0 (red), each sized from the area map in channel 1 (green)
AREA = {"class": "spot", "channel": 0, "decoding": "centre_map", "threshold": 0.5, "area_channel": 1}


# --- A minimal ONNX writer: just the protocol-buffer fields a 1x1 convolution and a max-pool need ---

def _varint(value: int) -> bytes:
    """A protocol-buffer variable-length integer."""
    value &= (1 << 64) - 1
    out = bytearray()
    while value > 0x7F:
        out.append(value & 0x7F | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _int(field: int, value: int) -> bytes:
    """An integer field."""
    return _varint(field << 3) + _varint(value)


def _bytes(field: int, data: bytes | str) -> bytes:
    """A length-delimited field: text, raw bytes or a nested message."""
    data = data.encode() if isinstance(data, str) else data
    return _varint(field << 3 | 2) + _varint(len(data)) + data


def _tensor(name: str, array) -> bytes:
    """A float32 TensorProto (dims 1, data_type 2, name 8, raw_data 9)."""
    array = np.ascontiguousarray(array, dtype=np.float32)
    return b"".join(_int(1, d) for d in array.shape) + _int(2, 1) + _bytes(8, name) + _bytes(9, array.tobytes())


def _value(name: str, dims) -> bytes:
    """A float32 ValueInfoProto; a dimension given as text has no fixed size."""
    shape = b"".join(_bytes(1, _int(1, d) if isinstance(d, int) else _bytes(2, d)) for d in dims)
    return _bytes(1, name) + _bytes(2, _bytes(1, _int(1, 1) + _bytes(2, shape)))


def _node(op: str, inputs: list[str], outputs: list[str], **ints) -> bytes:
    """A NodeProto; keyword arguments become integer-list attributes."""
    attributes = b"".join(_bytes(5, _bytes(1, key) + b"".join(_int(8, v) for v in values) + _int(20, 7))
                          for key, values in ints.items())
    return b"".join(_bytes(1, i) for i in inputs) + b"".join(_bytes(2, o) for o in outputs) + _bytes(4, op) + attributes


def colour_network(path, weights, bias=None, size=("h", "w"), pool: bool = False) -> None:
    """A 1x1 convolution: output channel k is the sum over colours c of weights[k][c] * colour c, plus bias[k].

    size fixes the input's height and width when given as numbers; pool halves the output with a 2x2 max-pool.
    """
    w = np.asarray(weights, np.float32)[:, :, None, None]
    b = np.zeros(len(w), np.float32) if bias is None else np.asarray(bias, np.float32)
    nodes = [_node("Conv", ["image", "w", "b"], ["maps" if not pool else "full"])]
    if pool:
        nodes.append(_node("MaxPool", ["full"], ["maps"], kernel_shape=[2, 2], strides=[2, 2]))
    graph = (b"".join(_bytes(1, n) for n in nodes) + _bytes(2, "test") + _bytes(5, _tensor("w", w)) + _bytes(5, _tensor("b", b))
             + _bytes(11, _value("image", [1, 3, *size])) + _bytes(12, _value("maps", [1, len(w), "oh", "ow"])))
    path.write_bytes(_int(1, 8) + _bytes(7, graph) + _bytes(8, _int(2, 17)))


# --- Helpers ---

def onnx_folder(tmp_path, settings: dict, classes=("spot",), weights=RED, bias=None, size=("h", "w"), pool=False, name="net"):
    """A model folder with model.json for the built-in runner and a tiny network, and no Python file."""
    decode = [{"class": classes[0], "channel": 0, "decoding": "centre_map", "threshold": 0.5}]
    folder = write_model(tmp_path / name, {"name": name, "adapter": ADAPTER, "classes": list(classes),
                                           "onnx": {"file": "net.onnx", "decode": decode, **settings}})
    colour_network(folder / "net.onnx", weights, bias, size, pool)
    return folder


def picture(height=60, width=80, spots=(), colour=(255, 0, 0)) -> np.ndarray:
    """A black RGB picture with single coloured pixels at the (x, y) spots."""
    image = np.zeros((height, width, 3), np.uint8)
    for x, y in spots:
        image[y, x] = colour
    return image


def run(folder, image, cancel=None) -> list[dict]:
    """Load the folder's model through Inferra's own loader and run it on the picture."""
    detector = load_detector(read_spec("net", folder), "cpu")
    return detector.detect(image, cancel=cancel)


def places(found) -> set:
    """The (class, x, y) of each object, rounded to a tenth of a pixel."""
    return {(o["cls"], round(o["x"], 1), round(o["y"], 1)) for o in found}


def circle(x: float, y: float, area: float, ratio: float = 1.0) -> list[float]:
    """The box around a circle of the given area (network pixels) at x, y, in picture pixels."""
    r = math.sqrt(area / math.pi) * ratio
    return [x - r, y - r, x + r, y + r]


# --- Running networks ---

@needs_runtime
def test_a_folder_with_only_model_json_and_an_onnx_file_is_listed_and_runs(tmp_path):
    onnx_folder(tmp_path, {})
    spec = next(s for s in list_models(tmp_path) if s.id == "net")
    assert spec.available and spec.adapter == ADAPTER and not list(spec.folder.glob("*.py"))
    found = load_detector(spec, "cpu").detect(picture(spots=[(10, 20), (50, 40)]))
    assert places(found) == {("spot", 10, 20), ("spot", 50, 40)}
    assert all(o["score"] == pytest.approx(1.0) and "box" not in o for o in found)


@needs_runtime
def test_a_class_name_with_half_a_character_is_the_same_in_the_list_and_in_a_run(tmp_path):
    folder = onnx_folder(tmp_path, {}, classes=("sp\ud800ot",))
    assert read_spec("net", folder).classes == ("sp?ot",)
    assert places(run(folder, picture(spots=[(10, 20)]))) == {("sp?ot", 10, 20)}


@needs_runtime
def test_centre_map_keeps_peaks_above_the_threshold(tmp_path):
    image = picture(spots=[(10, 20)])
    image[40, 50] = (100, 0, 0)  # 100 / 255 is below the threshold of 0.5
    assert places(run(onnx_folder(tmp_path, {}), image)) == {("spot", 10, 20)}


@needs_runtime
def test_centre_map_keeps_only_the_strongest_peak_within_min_distance(tmp_path):
    image = picture(spots=[(10, 20)])
    image[20, 13] = (200, 0, 0)
    near = [{"class": "spot", "channel": 0, "decoding": "centre_map", "threshold": 0.5, "min_distance": 3}]
    assert places(run(onnx_folder(tmp_path, {"decode": near}, name="near"), image)) == {("spot", 10, 20)}
    assert len(run(onnx_folder(tmp_path, {}, name="far"), image)) == 2


@needs_runtime
def test_centre_map_applies_sigmoid_to_logits(tmp_path):
    decode = [{"class": "spot", "channel": 0, "decoding": "centre_map", "activation": "sigmoid", "threshold": 0.5}]
    found = run(onnx_folder(tmp_path, {"decode": decode}, weights=[[10, 0, 0]], bias=[-5]), picture(spots=[(10, 20)]))
    assert len(found) == 1 and found[0]["score"] == pytest.approx(1 / (1 + np.exp(-5)), abs=1e-6)


@needs_runtime
def test_softmax_turns_class_logits_into_probabilities(tmp_path):
    decode = [{"class": "spot", "channel": 1, "decoding": "centre_map", "activation": "softmax", "threshold": 0.9}]
    folder = onnx_folder(tmp_path, {"decode": decode}, weights=[[-10, 0, 0], [10, 0, 0]], bias=[5, -5])
    found = run(folder, picture(spots=[(10, 20)]))
    assert places(found) == {("spot", 10, 20)} and found[0]["score"] == pytest.approx(1 / (1 + np.exp(-10)), abs=1e-6)


@needs_runtime
def test_mask_turns_connected_pieces_into_objects_with_a_centre_and_a_box(tmp_path):
    image = picture()
    image[8:14, 5:15] = (255, 0, 0)  # a 10 x 6 piece
    image[30:32, 40:42] = (255, 0, 0)  # a 2 x 2 speck, smaller than min_area
    decode = [{"class": "spot", "channel": 0, "decoding": "mask", "threshold": 0.5, "min_area": 10}]
    found = run(onnx_folder(tmp_path, {"decode": decode}), image)
    assert len(found) == 1
    assert (found[0]["x"], found[0]["y"]) == pytest.approx((9.5, 10.5))
    assert found[0]["box"] == pytest.approx([4.5, 7.5, 14.5, 13.5]) and found[0]["score"] == pytest.approx(1.0)


@needs_runtime
def test_mask_pieces_carry_their_traced_outline(tmp_path):
    image = picture(spots=[(60, 40)])
    image[8:14, 5:15] = (255, 0, 0)  # a 10 x 6 piece; its outline runs through its edge pixels' centres
    decode = [{"class": "spot", "channel": 0, "decoding": "mask", "threshold": 0.5, "min_area": 10},
              {"class": "spot", "channel": 0, "decoding": "centre_map", "threshold": 0.5, "min_distance": 3}]
    found = run(onnx_folder(tmp_path, {"decode": decode}), image)
    (piece,) = [o for o in found if "box" in o]
    assert outline_box(piece["outline"]) == pytest.approx([5, 8, 14, 13])
    assert not any("outline" in o for o in found if "box" not in o)


@needs_runtime
def test_two_channels_feed_two_classes_with_their_own_decoding(tmp_path):
    image = picture(spots=[(10, 20)])
    image[40:44, 50:54] = (0, 255, 0)
    decode = [{"class": "red", "channel": 0, "decoding": "centre_map", "threshold": 0.5},
              {"class": "green", "channel": 1, "decoding": "mask", "threshold": 0.5, "min_area": 4}]
    found = run(onnx_folder(tmp_path, {"decode": decode}, classes=("red", "green"), weights=[*RED, *GREEN]), image)
    assert places(found) == {("red", 10, 20), ("green", 51.5, 41.5)}


@needs_runtime
def test_centre_map_sizes_each_peak_from_its_share_of_the_area_channel(tmp_path):
    image = picture()
    image[10:20, 10:30] = (0, 255, 0)  # a 20 x 10 area piece that two peaks share, 100 pixels each
    image[28:33, 58:63] = (0, 255, 0)  # a 5 x 5 piece with one peak
    image[28:33, 65:70] = (0, 255, 0)  # a 5 x 5 piece with no peak: nearest to the peak beside it, but not its own
    for x, y in [(14, 14), (25, 14), (60, 30)]:
        image[y, x] = (255, 255, 0)
    image[45, 40] = (255, 0, 0)  # a peak outside every area piece keeps its own pixel
    found = run(onnx_folder(tmp_path, {"decode": [AREA]}, weights=[*RED, *GREEN]), image)
    boxes = {(o["x"], o["y"]): o["box"] for o in found}
    areas = {(14, 14): 100, (25, 14): 100, (60, 30): 25, (40, 45): 1}
    assert set(boxes) == set(areas)
    assert all(boxes[(x, y)] == pytest.approx(circle(x, y, area)) for (x, y), area in areas.items())


@needs_runtime
def test_the_area_channel_has_its_own_threshold(tmp_path):
    image = picture(spots=[(10, 20)])
    image[18:23, 8:13, 1] = 100  # a 5 x 5 area piece at 100 / 255, below the default area threshold of 0.5
    for name, entry, area in [("default", AREA, 1), ("low", {**AREA, "area_threshold": 0.3}, 25)]:
        found = run(onnx_folder(tmp_path, {"decode": [entry]}, weights=[*RED, *GREEN], name=name), image)
        assert found[0]["box"] == pytest.approx(circle(10, 20, area))


@needs_runtime
def test_area_sizes_are_given_in_the_pictures_pixels(tmp_path):
    image = picture(64, 64)
    image[26:34, 16:24] = (0, 255, 0)  # 8 x 8 picture pixels are 4 x 4 network pixels at half size
    image[30:32, 20:22] = (255, 255, 0)  # 2 x 2 pixels become one peak at half size
    found = run(onnx_folder(tmp_path, {"scale": 0.5, "decode": [AREA]}, weights=[*RED, *GREEN]), image)
    assert len(found) == 1 and found[0]["box"] == pytest.approx(circle(20.5, 30.5, 16, ratio=2))


@needs_runtime
def test_a_mask_can_give_the_box_of_a_circle_with_the_pieces_area(tmp_path):
    image = picture()
    image[8:14, 5:15] = (255, 0, 0)  # a 10 x 6 piece of 60 pixels, centred at 9.5, 10.5
    decode = [{"class": "spot", "channel": 0, "decoding": "mask", "threshold": 0.5, "box": "circle"}]
    found = run(onnx_folder(tmp_path, {"decode": decode}), image)
    assert len(found) == 1 and found[0]["box"] == pytest.approx(circle(9.5, 10.5, 60))


@needs_runtime
def test_scale_maps_objects_back_to_the_pictures_pixels(tmp_path):
    image = picture(64, 64)
    image[30:32, 20:22] = (255, 0, 0)  # 2 x 2 pixels become one pixel at half size
    found = run(onnx_folder(tmp_path, {"scale": 0.5}), image)
    assert places(found) == {("spot", 20.5, 30.5)}


@needs_runtime
def test_bgr_channel_order_feeds_blue_first(tmp_path):
    image = picture(spots=[(10, 20)], colour=(0, 0, 255))
    assert places(run(onnx_folder(tmp_path, {"channels": "bgr"}, name="bgr"), image)) == {("spot", 10, 20)}
    assert run(onnx_folder(tmp_path, {}, name="rgb"), image) == []


@needs_runtime
def test_patches_find_the_same_objects_as_one_pass(tmp_path):
    spots = [(0, 0), (15, 15), (16, 16), (23, 31), (24, 33), (47, 2), (79, 59), (40, 30)]
    one_pass = run(onnx_folder(tmp_path, {}, name="whole"), picture(spots=spots))
    patched = run(onnx_folder(tmp_path, {"patch": 32, "overlap": 8}, name="patched"), picture(spots=spots))
    assert places(patched) == places(one_pass) == {("spot", x, y) for x, y in spots}
    assert len(patched) == len(spots)


@needs_runtime
def test_a_network_with_a_fixed_size_runs_in_patches_of_that_size(tmp_path):
    folder = onnx_folder(tmp_path, {"patch": 32, "overlap": 4}, size=(32, 32))
    assert places(run(folder, picture(spots=[(5, 5), (70, 50)]))) == {("spot", 5, 5), ("spot", 70, 50)}


@needs_runtime
def test_padding_to_a_multiple_leaves_no_object_in_the_padding(tmp_path):
    spots = [(10, 48), (38, 3), (20, 49)]  # reflection mirrors the first two into the padding below and to the right
    found = run(onnx_folder(tmp_path, {"pad_multiple": 32}), picture(50, 40, spots=spots))
    assert places(found) == {("spot", x, y) for x, y in spots}


@needs_runtime
def test_cancel_stops_before_the_next_patch_and_progress_is_reported(tmp_path):
    class Cancel:
        def __init__(self):
            self.calls, self.reported = 0, []

        def __call__(self):
            self.calls += 1
            return self.calls > 1

        def progress(self, done, total):
            self.reported.append((done, total))

    cancel = Cancel()
    with pytest.raises(Cancelled):
        run(onnx_folder(tmp_path, {"patch": 32, "overlap": 8}), picture(), cancel=cancel)
    assert cancel.reported == [(1, 9)]


@needs_runtime
def test_cancel_stops_a_one_pass_run(tmp_path):
    with pytest.raises(Cancelled):
        run(onnx_folder(tmp_path, {}), picture(), cancel=lambda: True)


@needs_runtime
def test_an_output_smaller_than_the_input_is_refused_with_a_reason(tmp_path):
    with pytest.raises(ValueError, match="same height and width"):
        run(onnx_folder(tmp_path, {}, pool=True), picture())


@needs_runtime
def test_a_channel_the_network_does_not_have_is_refused_at_load(tmp_path):
    decode = [{"class": "spot", "channel": 2, "decoding": "centre_map", "threshold": 0.5}]
    folder = onnx_folder(tmp_path, {"decode": decode}, weights=[*RED, *GREEN])
    with pytest.raises(ValueError, match=r"channel 2.*2 output channels"):
        load_detector(read_spec("net", folder), "cpu")


@needs_runtime
def test_an_area_channel_the_network_does_not_have_is_refused_at_load(tmp_path):
    folder = onnx_folder(tmp_path, {"decode": [{**AREA, "area_channel": 2}]}, weights=[*RED, *GREEN])
    with pytest.raises(ValueError, match=r"channel 2 \(area_channel\).*2 output channels"):
        load_detector(read_spec("net", folder), "cpu")


@needs_runtime
def test_a_fixed_size_network_needs_the_patch_setting(tmp_path):
    with pytest.raises(ValueError, match=r"takes pictures of 32 x 32.*onnx.patch"):
        load_detector(read_spec("net", onnx_folder(tmp_path, {}, size=(32, 32))), "cpu")


def test_the_graphics_card_is_used_only_when_asked_for_and_installed():
    gpu = ["CUDAExecutionProvider", "CPUExecutionProvider"]
    assert providers("cuda:1", gpu) == [("CUDAExecutionProvider", {"device_id": 1}), "CPUExecutionProvider"]
    assert providers("cuda", ["CPUExecutionProvider"]) == ["CPUExecutionProvider"]
    assert providers("cpu", gpu) == ["CPUExecutionProvider"]


def test_area_resize_averages_the_pixels_each_output_pixel_covers():
    row = np.array([[[0], [10], [20], [30], [40]]], np.uint8).repeat(3, axis=2)  # 1 x 5 pixels
    assert resize_area(row, 0.5)[0, :, 0].tolist() == [10, 30]  # round(2.5) = 2 pixels, each over 3 inputs
    square = np.arange(16, dtype=np.uint8).reshape(4, 4, 1).repeat(3, axis=2)
    assert resize_area(square, 0.5)[..., 0].tolist() == [[2, 4], [10, 12]]  # 2.5 and 4.5 round to even
    assert (resize_area(square, 1.0) == square).all()
