"""The built-in ONNX runner's settings: the "onnx" block of model.json, read and checked.

A model exported to ONNX needs no Python file. Its model.json says "adapter": "builtin:onnx" and holds
an "onnx" block that tells the runner how to feed the network and how to read what it gives back:

    "onnx": {
        "file": "model.onnx",          the network, a file inside the model folder
        "scale": 0.5,                  the picture enters the network at this size (default 1)
        "patch": 512, "overlap": 64,   cut the picture into patches of this size (default: whole)
        "pad_multiple": 32,            pad the picture's sides to a multiple of this (default 1)
        "pad_mode": "reflect",         what fills the padding: reflect, edge, black or white
        "channels": "rgb",             the colour order the network takes: rgb or bgr
        "pixels": "0-1",               pixel values from 0 to 1 or from 0 to 255, before mean and std
        "mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225],   in the network's colour order
        "output": "maps",              the output to read (default: the first)
        "decode": [{"class": "plaque", "channel": 0, "decoding": "centre_map", "activation": "sigmoid",
                    "threshold": 0.5, "min_distance": 2}]
    }

A centre_map entry may size each object from an area map in another channel: "area_channel": 1, with
"area_activation" (default: the entry's own activation) and "area_threshold" (default 0.5). A mask entry
may give each piece the box of a circle with the piece's area instead of the box around its pixels:
"box": "circle" (default "pixels"). Each reason a setting is refused names the setting, so a person can
correct model.json.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path

ADAPTER = "builtin:onnx"  # the "adapter" of a model that runs on the built-in runner
INSTALL = ("this model runs on the built-in ONNX runner, which is not installed: "
           "run `uv sync --extra onnx` in the Inferra folder")
SETTINGS = ("file", "scale", "patch", "overlap", "pad_multiple", "pad_mode", "channels", "pixels", "mean", "std",
            "output", "decode", "areas")
AREAS_SETTINGS = ("output", "channels", "none_channel")  # the settings of "areas"
# The settings each decoding takes: peaks may be sized from an area map, pieces may take a circle's box
DECODER_SETTINGS = {"centre_map": ("class", "channel", "decoding", "activation", "threshold", "min_distance",
                                   "area_channel", "area_activation", "area_threshold"),
                    "mask": ("class", "channel", "decoding", "activation", "threshold", "min_area", "box")}
AREA_SETTINGS = ("area_activation", "area_threshold")  # they need area_channel
ACTIVATIONS = ("none", "sigmoid", "softmax")
BOXES = ("pixels", "circle")  # a mask piece's box: around its pixels, or around a circle of its area
PAD_MODES = ("reflect", "edge", "black", "white")
CHANNEL_ORDERS = ("rgb", "bgr")
PIXEL_RANGES = ("0-1", "0-255")
DECODE_MAX = 64  # entries in "decode", the same limit as a model's classes


@dataclass(frozen=True)
class Decoder:
    """How one output channel becomes objects of one class."""

    cls: str
    channel: int
    decoding: str  # "centre_map": one object per peak; "mask": one object per connected piece
    activation: str = "none"  # applied to the output before the threshold
    threshold: float = 0.5
    min_distance: int = 1  # centre_map: network pixels within which a larger peak hides a smaller one
    min_area: int = 1  # mask: the smallest piece kept, in network pixels
    area_channel: int | None = None  # centre_map: the channel whose map gives each peak its area; None gives no box
    area_activation: str = "none"
    area_threshold: float = 0.5
    box: str = "pixels"  # mask: "pixels" or "circle"


@dataclass(frozen=True)
class AreaDecoder:
    """How output channels become areas, a class for each pixel: the class whose channel holds the highest value."""

    output: str  # the name of the areas output the model's card declares
    channels: tuple[int, ...]  # one output channel for each class of that output, in the classes' order
    none_channel: int | None = None  # a channel that stands for no class, such as the background


@dataclass(frozen=True)
class OnnxSettings:
    """How the runner feeds the network a picture and reads objects from its output."""

    file: str
    decode: tuple[Decoder, ...]
    scale: float = 1.0
    patch: int | None = None  # None runs the whole picture at once
    overlap: int = 0
    pad_multiple: int = 1
    pad_mode: str = "reflect"
    channels: str = "rgb"
    pixels: str = "0-1"
    mean: tuple[float, ...] = (0.0, 0.0, 0.0)
    std: tuple[float, ...] = (1.0, 1.0, 1.0)
    output: str | None = None
    areas: AreaDecoder | None = None  # None for a network that gives no areas


def runtime_installed() -> bool:
    """True when the runner's libraries (the `onnx` extra: onnxruntime and scipy) can be imported, without importing them."""
    return find_spec("onnxruntime") is not None and find_spec("scipy") is not None


def _known(block: dict, allowed, where: str) -> None:
    """Refuse a setting the runner does not know, which is most often a typing mistake."""
    for key in block:
        if key not in allowed:
            raise ValueError(f"unknown setting {where}.{key}; the settings here are {', '.join(allowed)}")


def _choice(block: dict, key: str, choices: tuple[str, ...], where: str) -> str:
    """A setting that takes one of a few words; the first word is the default."""
    value = block.get(key, choices[0])
    if value not in choices:
        raise ValueError(f"{where}.{key} must be one of {', '.join(choices)}, not {value!r}")
    return value


def _whole(block: dict, key: str, default: int | None, low: int, where: str) -> int | None:
    """A setting that takes a whole number of at least low."""
    value = block.get(key, default)
    if value is None and default is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < low:
        raise ValueError(f"{where}.{key} must be a whole number of at least {low}, not {value!r}")
    return value


def _number(value, what: str) -> float:
    """A JSON number as a float; refuses text, true and false."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{what} must be a number, not {value!r}")
    try:
        return float(value)
    except OverflowError:
        raise ValueError(f"{what} is too large") from None


def _three(block: dict, key: str, default: tuple[float, ...], where: str) -> tuple[float, ...]:
    """A setting that takes three numbers, one per colour channel."""
    value = block.get(key, list(default))
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{where}.{key} must be three numbers, one per colour channel in the network's colour order")
    return tuple(_number(v, f"each number of {where}.{key}") for v in value)


def _file(block: dict, folder: Path) -> str:
    """The network's file name, which must name an .onnx file inside the model folder."""
    name = block.get("file")
    if not isinstance(name, str) or not name.lower().endswith(".onnx"):
        raise ValueError('onnx.file must name an .onnx file in the model folder, such as "model.onnx"')
    if not (Path(folder) / name).resolve().is_relative_to(Path(folder).resolve()):
        raise ValueError(f"{name} must be a file inside the model folder")
    return name


def _threshold(entry: dict, key: str, activation: str, where: str) -> float:
    """A threshold, which must lie from 0 to below 1 when an activation turns the output into values between 0 and 1."""
    threshold = _number(entry.get(key, 0.5), f"{where}.{key}")
    if activation != "none" and not 0 <= threshold < 1:
        raise ValueError(f"{where}.{key} must be from 0 to below 1, because {activation} gives values between 0 and 1")
    return threshold


def _area(entry: dict, activation: str, where: str) -> dict:
    """A centre_map entry's area settings: which channel sizes each peak, its activation and its threshold."""
    if "area_channel" not in entry:
        for key in AREA_SETTINGS:
            if key in entry:
                raise ValueError(f"{where}.{key} needs {where}.area_channel, the output channel that holds each object's area")
        return {}
    area_activation = _choice({"area_activation": activation, **entry}, "area_activation", ACTIVATIONS, where)
    return {"area_channel": _whole(entry, "area_channel", 0, 0, where), "area_activation": area_activation,
            "area_threshold": _threshold(entry, "area_threshold", area_activation, where)}


def _decoder(entry, index: int, classes: tuple[str, ...]) -> Decoder:
    """One entry of "decode", checked."""
    where = f"onnx.decode[{index}]"
    if not isinstance(entry, dict):
        raise ValueError(f"{where} must be a JSON object such as {{\"class\": \"cell\", \"channel\": 0, \"decoding\": \"mask\"}}")
    decoding = entry.get("decoding")
    if decoding not in DECODER_SETTINGS:
        raise ValueError(f'{where}.decoding must be "centre_map" (a peak per object) or "mask" (a piece per object)')
    _known(entry, DECODER_SETTINGS[decoding], where)
    cls = entry.get("class")
    if cls not in classes:
        raise ValueError(f"{where}.class {cls!r} is not one of the model's classes: {', '.join(classes)}")
    activation = _choice(entry, "activation", ACTIVATIONS, where)
    threshold = _threshold(entry, "threshold", activation, where)
    if "channel" not in entry:
        raise ValueError(f"{where}.channel must say which output channel to read, counting from 0")
    return Decoder(cls=cls, channel=_whole(entry, "channel", 0, 0, where), decoding=decoding, activation=activation, threshold=threshold,
                   min_distance=_whole(entry, "min_distance", 1, 1, where), min_area=_whole(entry, "min_area", 1, 1, where),
                   box=_choice(entry, "box", BOXES, where), **_area(entry, activation, where))


def _areas(block: dict, card: dict) -> AreaDecoder | None:
    """The "areas" setting, checked against the areas output the card declares; None when there is none."""
    entry = block.get("areas")
    if entry is None:
        return None
    where = "onnx.areas"
    if not isinstance(entry, dict):
        raise ValueError(f'{where} must be a JSON object such as {{"output": "tissue", "channels": [1, 2], "none_channel": 0}}')
    _known(entry, AREAS_SETTINGS, where)
    declared = card.get("outputs") if isinstance(card.get("outputs"), list) and card.get("format") == 2 else []
    wanted = entry.get("output")
    named = next((o for o in declared if isinstance(o, dict) and o.get("name") == wanted and o.get("kind") == "areas"), None)
    if not isinstance(wanted, str) or not wanted or named is None:
        raise ValueError(f'{where}.output must name an output of the kind "areas" that the card declares under "outputs", '
                         'in a card that says "format": 2')
    channels = entry.get("channels")
    whole = isinstance(channels, list) and all(type(c) is int and c >= 0 for c in channels)
    classes = named.get("classes") if isinstance(named.get("classes"), list) else []
    if not whole or not classes or len(channels) != len(classes) or len(set(channels)) != len(channels):
        raise ValueError(f"{where}.channels must list one different output channel, counting from 0, for each of the "
                         f"{len(classes)} classes of the output {wanted!r}, in their order; the output needs at least one class")
    none_channel = _whole(entry, "none_channel", None, 0, where)
    if none_channel in channels:
        raise ValueError(f"{where}.none_channel ({none_channel}) is also one of {where}.channels")
    return AreaDecoder(output=wanted, channels=tuple(channels), none_channel=none_channel)


def _patching(block: dict) -> tuple[int | None, int, int]:
    """The patch size, overlap and padding multiple, checked against each other."""
    patch = _whole(block, "patch", None, 1, "onnx")
    overlap = _whole(block, "overlap", 0, 0, "onnx")
    multiple = _whole(block, "pad_multiple", 1, 1, "onnx")
    if patch is None and overlap:
        raise ValueError("onnx.overlap needs onnx.patch: without a patch size the whole picture runs at once")
    if patch is not None and overlap >= patch:
        raise ValueError(f"onnx.overlap ({overlap}) must be smaller than onnx.patch ({patch})")
    if patch is not None and patch % multiple:
        raise ValueError(f"onnx.patch ({patch}) must be a multiple of onnx.pad_multiple ({multiple})")
    return patch, overlap, multiple


def read_settings(card: dict, folder: Path, classes: tuple[str, ...]) -> OnnxSettings:
    """The runner's settings from a model.json. Raises ValueError with a reason that names the setting."""
    block = card.get("onnx")
    if not isinstance(block, dict):
        raise ValueError('a model with "adapter": "builtin:onnx" needs an "onnx" block in model.json')
    _known(block, SETTINGS, "onnx")
    scale = _number(block.get("scale", 1.0), "onnx.scale")
    if scale <= 0:
        raise ValueError("onnx.scale must be above 0, such as 0.5 for a network that sees the picture at half size")
    std = _three(block, "std", (1.0, 1.0, 1.0), "onnx")
    if 0 in std:
        raise ValueError("onnx.std must be three numbers that are not 0, because the pixels are divided by them")
    areas = _areas(block, card)
    entries = block.get("decode", [] if areas else None)  # a network that gives only areas finds no objects
    if not isinstance(entries, list) or not (0 if areas else 1) <= len(entries) <= DECODE_MAX:
        raise ValueError("onnx.decode must list, for each class, the output channel to read and how to decode it")
    output = block.get("output")
    if output is not None and (not isinstance(output, str) or not output):
        raise ValueError("onnx.output must be the name of one of the network's outputs")
    patch, overlap, multiple = _patching(block)
    return OnnxSettings(
        file=_file(block, folder), decode=tuple(_decoder(e, i, tuple(classes)) for i, e in enumerate(entries)),
        scale=scale, patch=patch, overlap=overlap, pad_multiple=multiple,
        pad_mode=_choice(block, "pad_mode", PAD_MODES, "onnx"), channels=_choice(block, "channels", CHANNEL_ORDERS, "onnx"),
        pixels=_choice(block, "pixels", PIXEL_RANGES, "onnx"), mean=_three(block, "mean", (0.0, 0.0, 0.0), "onnx"), std=std,
        output=output, areas=areas,
    )


def check_model(card: dict, folder: Path, classes: tuple[str, ...]) -> tuple[str, str]:
    """The network's file name and why the model cannot run ("" when it can).

    Raises ValueError when the settings are not valid; a missing network file or a missing onnxruntime
    only makes the model unavailable, with the reason, as a missing weights file does for other models.
    """
    settings = read_settings(card, folder, classes)
    if not (Path(folder) / settings.file).is_file():
        return settings.file, f"the network file {settings.file} is not in the model folder"
    if not runtime_installed():
        return settings.file, INSTALL
    return settings.file, ""
