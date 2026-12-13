"""The built-in ONNX runner: runs a network exported to ONNX from its model.json alone, with no Python file.

load() reads the "onnx" block of model.json (see inferra.onnx.settings) and opens the network with
onnxruntime, on the graphics card only when the device asks for one and onnxruntime can use it.
detect() resizes the picture, runs the network on it whole or in overlapping patches, joins the
patches' output maps into one, decodes the maps into objects and returns them in the picture's pixels.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

import numpy as np

from inferra.json_files import read_json
from inferra.onnx.decoding import check_channels, decode_maps
from inferra.onnx.pixels import pad, resize_area, to_input
from inferra.onnx.settings import INSTALL, OnnxSettings, read_settings
from inferra.tiling import Cancelled

log = logging.getLogger(__name__)

MODEL_FILE = "model.json"
INPUT_TYPES = {"tensor(float)": np.float32, "tensor(float16)": np.float16}
QUIET = 3  # onnxruntime's log level for errors only, so its warnings do not fill Inferra's log


def providers(device: str, available: list[str]) -> list:
    """The onnxruntime providers for a device: the graphics card first when the device names one ("cuda" or
    "cuda:1") and onnxruntime can use it, otherwise the processor alone."""
    name, _, index = str(device).partition(":")
    if name == "cuda" and "CUDAExecutionProvider" in available:
        return [("CUDAExecutionProvider", {"device_id": int(index) if index.isdigit() else 0}), "CPUExecutionProvider"]
    return ["CPUExecutionProvider"]


def _origins(length: int, patch: int, stride: int) -> list[int]:
    """Patch origins along one side, stride apart, until the patches cover [0, length)."""
    origins = [0]
    while origins[-1] + patch < length:
        origins.append(origins[-1] + stride)
    return origins


def _owned(origins: list[int], patch: int, length: int) -> list[tuple[int, int]]:
    """The part of the side each patch gives the joined map: neighbours split their overlap in the middle."""
    cuts = [(origins[i] + patch + origins[i + 1]) // 2 for i in range(len(origins) - 1)]
    return list(zip([0, *cuts], [*cuts, length]))


def _input_name(session, settings: OnnxSettings) -> str:
    """The network's one input, checked against what the runner feeds it. Raises ValueError with the reason."""
    inputs = session.get_inputs()
    if len(inputs) != 1:
        raise ValueError(f"The network takes {len(inputs)} inputs; the built-in runner feeds it one picture.")
    shape, kind = inputs[0].shape, inputs[0].type
    if len(shape) != 4 or (isinstance(shape[1], int) and shape[1] != 3):
        raise ValueError(f"The network's input has the shape {shape}; the runner feeds pictures shaped (1, 3, height, width).")
    if kind not in INPUT_TYPES:
        raise ValueError(f"The network takes {kind}; the runner feeds float32 or float16 pictures.")
    height, width = shape[2], shape[3]
    if isinstance(height, int) and isinstance(width, int):
        if settings.patch is None:
            raise ValueError(f"The network takes pictures of {height} x {width} pixels only: set onnx.patch to {height} "
                             "so the runner cuts pictures into patches of that size.")
        if (height, width) != (settings.patch, settings.patch):
            raise ValueError(f"onnx.patch is {settings.patch}, but the network takes pictures of {height} x {width} pixels only.")
    return inputs[0].name


def _output_name(session, settings: OnnxSettings) -> str:
    """The output the runner reads, checked against the decode entries. Raises ValueError with the reason."""
    outputs = {o.name: o for o in session.get_outputs()}
    name = settings.output or next(iter(outputs))
    if name not in outputs:
        raise ValueError(f"onnx.output is {name!r}, but the network's outputs are {', '.join(outputs)}.")
    channels = outputs[name].shape[1] if len(outputs[name].shape) == 4 else None
    if isinstance(channels, int):  # a network whose channel count is not fixed is checked when it runs
        check_channels(settings.decode, channels)
    return name


class OnnxModel:
    """A model folder's network, run by the built-in runner: load(folder, device, options), then detect(image)."""

    def load(self, folder: Path, device: str, options: dict | None = None) -> None:
        """Read model.json's "onnx" block and open the network. Raises ValueError or RuntimeError with the reason."""
        folder = Path(folder)
        card = read_json(folder / MODEL_FILE, whole_text=True)  # the class names as the model list has them
        self.settings = read_settings(card, folder, tuple(card.get("classes", ["object"])))
        try:
            import onnxruntime
        except ImportError as error:
            raise RuntimeError(INSTALL) from error
        session_options = onnxruntime.SessionOptions()
        session_options.log_severity_level = QUIET
        chosen = providers(device, onnxruntime.get_available_providers())
        self.session = onnxruntime.InferenceSession(str(folder / self.settings.file), session_options, providers=chosen)
        self.input_name = _input_name(self.session, self.settings)
        self.input_type = INPUT_TYPES[self.session.get_inputs()[0].type]
        self.output_name = _output_name(self.session, self.settings)
        log.info("ONNX model %s runs on %s", folder.name, self.session.get_providers()[0])

    def detect(self, image: np.ndarray, cancel: Callable[[], bool] | None = None) -> list[dict] | dict:
        """The objects in an RGB picture, {"x", "y", "cls", "score"} and for pieces "box" and "outline", in the
        picture's pixels. A network whose settings read areas gives {"objects", "areas"}: beside the objects, a
        map of class numbers at the size the network saw the picture, by the output's name.

        cancel is called before each patch and raises Cancelled when it returns True; when it also has
        progress(done, total), that is called after each patch.
        """
        picture = np.asarray(image)[..., :3]
        small = resize_area(picture, self.settings.scale)
        maps = self._maps(small, cancel)
        ratio_y, ratio_x = picture.shape[0] / small.shape[0], picture.shape[1] / small.shape[1]
        objects = decode_maps(maps, self.settings.decode, ratio_x, ratio_y)
        areas = self.settings.areas
        return {"objects": objects, "areas": {areas.output: class_map(maps, areas)}} if areas else objects

    def _run(self, image: np.ndarray) -> np.ndarray:
        """The network's output maps (C, H, W) as float32 for one uint8 picture. Raises ValueError for an unusable output."""
        tensor = to_input(image, self.settings).astype(self.input_type, copy=False)
        (out,) = self.session.run([self.output_name], {self.input_name: tensor})
        if out.ndim != 4 or out.shape[0] != 1:
            raise ValueError(f"The network's output has the shape {out.shape}; the runner reads (1, channels, height, width).")
        if out.shape[2:] != tensor.shape[2:]:
            raise ValueError(f"The network's output is {out.shape[2]} x {out.shape[3]} pixels for an input of {tensor.shape[2]} x "
                             f"{tensor.shape[3]}; the runner needs outputs with the same height and width as the input.")
        return out[0].astype(np.float32, copy=False)

    def _maps(self, image: np.ndarray, cancel: Callable[[], bool] | None) -> np.ndarray:
        """The output maps for the whole picture, from one run or from patches joined together."""
        if self.settings.patch is not None:
            return self._patched_maps(image, cancel)
        height, width = image.shape[:2]
        multiple = self.settings.pad_multiple
        if cancel is not None and cancel():
            raise Cancelled()
        maps = self._run(pad(image, (-height) % multiple, (-width) % multiple, self.settings.pad_mode))
        _report(cancel, 1, 1)
        return maps[:, :height, :width]

    def _patched_maps(self, image: np.ndarray, cancel: Callable[[], bool] | None) -> np.ndarray:
        """The output maps joined from overlapping patches; each patch gives the part nearest to its own centre."""
        height, width = image.shape[:2]
        patch, stride = self.settings.patch, self.settings.patch - self.settings.overlap
        ys, xs = _origins(height, patch, stride), _origins(width, patch, stride)
        padded = pad(image, ys[-1] + patch - height, xs[-1] + patch - width, self.settings.pad_mode)
        rows, cols = _owned(ys, patch, height), _owned(xs, patch, width)
        jobs = [(j, i) for j in range(len(ys)) for i in range(len(xs))]
        joined = None
        for done, (j, i) in enumerate(jobs, start=1):
            if cancel is not None and cancel():
                raise Cancelled()
            maps = self._run(padded[ys[j] : ys[j] + patch, xs[i] : xs[i] + patch])
            if joined is None:
                joined = np.empty((maps.shape[0], height, width), np.float32)
            (top, bottom), (left, right) = rows[j], cols[i]
            joined[:, top:bottom, left:right] = maps[:, top - ys[j] : bottom - ys[j], left - xs[i] : right - xs[i]]
            _report(cancel, done, len(jobs))
        return joined


def class_map(maps: np.ndarray, areas) -> np.ndarray:
    """The class number of each pixel from output maps (C, H, W): the class whose channel holds the highest
    value, counted from 1 in the order of the setting's channels, or 0 where the channel for no class is higher.
    Raises ValueError when the network has fewer channels than the setting names."""
    wanted = [*([areas.none_channel] if areas.none_channel is not None else []), *areas.channels]
    if max(wanted) >= maps.shape[0]:
        raise ValueError(f"onnx.areas names channel {max(wanted)}, but the network's output has {maps.shape[0]} channels, "
                         "counted from 0.")
    highest = np.argmax(maps[wanted], axis=0)
    return (highest if areas.none_channel is not None else highest + 1).astype(np.uint8)


def _report(cancel, done: int, total: int) -> None:
    """Tell the page how far the run is, when the cancel callback can hear it."""
    progress = getattr(cancel, "progress", None)
    if progress is not None:
        progress(done, total)
