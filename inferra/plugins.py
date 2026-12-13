"""The model contract: every model is a folder with a model.json and the Python code that runs it.

model.json describes the model; its "adapter" names a class in a .py file inside the same folder:

    {"name": "Spot finder", "adapter": "detector.py:Detector", "classes": ["spot"]}

The class has load(folder, device, options) and detect(image). The image is an RGB array; detect
returns one dictionary per object found, {"x", "y", "cls", "score"}, with the centre in pixels from
the image's top-left corner, and optionally "box": [left, top, right, bottom] and "outline": [[x, y], ...]
(at least 3 points, the first not written again at the end) in the same pixels. The centre is what is
counted and compared with human annotations; the box and the outline are drawn, and compared when the page pairs
by overlap. An outline of more
than 200 points is simplified, and one that cannot be read is left out with a warning, its object kept.

A card may declare "outputs", named results beside objects (inferra.outputs), such as a label for the whole
picture: {"name": "diagnosis", "kind": "label", "classes": ["benign", "malignant"]}. Its detect may then return
{"objects": [...], "labels": {"diagnosis": {"cls": "benign", "score": 0.9, "scores": {...}}}} in place of the
list of objects; an output of the kind "areas", "number", "heat" or "landmarks" comes back under "areas", "numbers",
"heat" or "landmarks" in the same way, as docs/export-contract.md describes. Such a card says "format": 2: in a card
of format 1, or without a format, "outputs" is not read,
because a card written before outputs existed may use the key for something of its own.

A model exported to ONNX needs no Python file: "adapter": "builtin:onnx" runs it on Inferra's built-in
runner, and model.json's "onnx" block says how to feed the network and decode its output (see
inferra.onnx.settings). The runner needs onnxruntime: `uv sync --extra onnx`.
"""

from __future__ import annotations

import hashlib
import importlib.util
import inspect
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from inferra.json_files import positive_number, read_json
from inferra.onnx import ADAPTER as ONNX_ADAPTER
from inferra.onnx import OnnxModel, check_model
from inferra.outputs import Output, read_outputs

log = logging.getLogger(__name__)

EXAMPLES_DIR = Path(__file__).resolve().parent / "examples"  # the example models that ship with Inferra
MODEL_FILE = "model.json"
# The highest model.json format this Inferra reads. A card without "format" is format 1, so cards written before
# the number existed keep working. Format 2 added "outputs"; a later Inferra that changes the card's fields raises it.
MODEL_FORMAT = 2
OUTPUTS_FORMAT = 2  # the card format from which "outputs" is read
RESERVED_ID = "marks"  # the page's choice that shows a file's marks, so no model may take it as its id
# The page names a choice of annotation set with a colon (such as "marks:<set id>"), so model ids never hold one
SET_CHOICE_MARK = ":"
COLOR = re.compile(r"#[0-9a-fA-F]{6}")
TEXT_MAX = 400  # characters kept of a model's description
NAME_MAX = 80
CLASSES_MAX = 64


@dataclass(frozen=True)
class ModelSpec:
    """What Inferra knows about a model before loading it."""

    id: str
    name: str
    folder: Path
    adapter: str = ""
    classes: tuple[str, ...] = ()
    target_classes: tuple[str, ...] = ()
    colors: dict = field(default_factory=dict)
    count_label: str = ""
    mpp: float | None = None  # the µm per pixel the model expects; None runs it at the picture's own pixels
    options: dict = field(default_factory=dict)
    projects: tuple[str, ...] = ()  # the projects that offer the model; empty means every one
    description: str = ""
    weights: str | None = None
    available: bool = True
    error: str = ""
    example: bool = False
    outputs: tuple[Output, ...] = ()  # the named results the model gives beside objects, such as a picture label
    skipped: tuple[str, ...] = ()  # the card's outputs of a kind this Inferra does not show, a few words each

    def public(self) -> dict:
        """The fields the page needs."""
        return {
            "id": self.id, "name": self.name, "classes": list(self.classes), "target_classes": list(self.target_classes),
            "colors": self.colors, "count_label": self.count_label, "mpp": self.mpp, "projects": list(self.projects),
            "description": self.description, "available": self.available, "error": self.error, "example": self.example,
            "outputs": [output.to_json() for output in self.outputs], "notes": list(self.notes()),
        }

    def notes(self) -> tuple[str, ...]:
        """One sentence for each output of the card that this Inferra does not show."""
        return tuple(f"The model's card declares the output {what}, which this Inferra does not show."
                     for what in self.skipped)

    def serves(self, project: str) -> bool:
        """Whether the model is offered in a project."""
        return not self.projects or project.lower() in self.projects


def inside(folder: Path, name: str) -> Path:
    """The path of a file named in model.json. Raises ValueError unless it stays inside the model folder."""
    path = (Path(folder) / name).resolve()
    if not path.is_relative_to(Path(folder).resolve()):
        raise ValueError(f"{name} must be a file inside the model folder")
    return path


def _strings(value, what: str, limit: int = CLASSES_MAX) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ValueError(f"{what} must be a list of names")
    return tuple(v[:NAME_MAX] for v in value[:limit])


def _python_adapter(card: dict, folder: Path) -> tuple[str | None, str]:
    """The weights file and why the model cannot run ("" when it can), for a model with its own Python file.

    Raises ValueError when "adapter" does not name a class in a .py file of the folder.
    """
    adapter = card["adapter"]
    file_name, _, class_name = str(adapter).rpartition(":")
    if not file_name.endswith(".py") or not class_name.isidentifier():
        raise ValueError(f"adapter {adapter!r} must name a class in a .py file of the folder, such as \"detector.py:Detector\", "
                         f"or be \"{ONNX_ADAPTER}\" for a network exported to ONNX")
    if not inside(folder, file_name).is_file():
        raise ValueError(f"{file_name} is not in the model folder")
    weights = card.get("weights")
    if weights is None:
        return None, ""
    inside(folder, str(weights))
    found = (Path(folder) / str(weights)).is_file()
    return str(weights), "" if found else f"the weights file {weights} is not in the model folder"


def _card_format(card: dict) -> int:
    """The format number a model card names, 1 when it names none.

    Raises ValueError when the number is not a whole number of 1 or more, or is higher than this Inferra reads.
    """
    found = card.get("format", 1)
    # JSON true reads as the number 1 in Python, so a bool is refused before the integer check
    if isinstance(found, bool) or not isinstance(found, int) or found < 1:
        raise ValueError("format must be a whole number of 1 or more")
    if found > MODEL_FORMAT:
        raise ValueError(f"this model card is format {found}; this Inferra reads format {MODEL_FORMAT}; update Inferra")
    return found


def read_spec(model_id: str, folder: Path, example: bool = False) -> ModelSpec:
    """A model's spec from its folder. Raises ValueError, KeyError or TypeError when model.json is not valid."""
    card = read_json(Path(folder) / MODEL_FILE, whole_text=True)
    if not isinstance(card, dict):
        raise ValueError("model.json must hold one JSON object")
    card_format = _card_format(card)  # before any other field, because a later format may rename them
    adapter = card["adapter"]
    classes = _strings(card.get("classes", ["object"]), "classes")
    targets = _strings(card["target_classes"], "target_classes") if "target_classes" in card else classes
    # A built-in runner's network file stands where a Python model's weights file stands
    weights, error = check_model(card, folder, classes) if adapter == ONNX_ADAPTER else _python_adapter(card, folder)
    mpp = card.get("mpp")
    if mpp is not None and positive_number(mpp) is None:
        raise ValueError("mpp must be a positive number of micrometres per pixel")
    options = card.get("options", {})
    if not isinstance(options, dict):
        raise ValueError("options must be a JSON object")
    colors = card.get("colors", {})
    colors = {str(k)[:NAME_MAX]: v for k, v in colors.items() if isinstance(v, str) and COLOR.fullmatch(v)} if isinstance(colors, dict) else {}
    projects = card.get("projects", card.get("use_cases", []))  # "use_cases" is the name Inferra 0.1 read
    # Outputs came with format 2; an earlier card's own "outputs" key is ignored, as any unknown key is. An output
    # of a kind a later Inferra shows is passed over and named, so the model still runs for what this one shows.
    declared = card.get("outputs", []) if card_format >= OUTPUTS_FORMAT else []
    outputs, skipped = read_outputs(declared, "model.json")
    return ModelSpec(
        id=model_id, name=str(card.get("name", model_id))[:NAME_MAX], folder=Path(folder), adapter=str(adapter),
        classes=classes, target_classes=targets, colors=colors, count_label=str(card.get("count_label", ""))[:40],
        mpp=float(mpp) if mpp is not None else None, options=options,
        projects=tuple(u.lower() for u in _strings(projects, "projects")) if projects else (),
        description=str(card.get("description", ""))[:TEXT_MAX], weights=weights, available=not error, error=error,
        example=example, outputs=outputs, skipped=skipped,
    )


def _broken(model_id: str, folder: Path, error: Exception, example: bool) -> ModelSpec:
    """A model folder whose model.json cannot be used: listed, but not usable, with the reason."""
    log.warning("model folder %s is not usable: %s", folder, error)
    return ModelSpec(id=model_id, name=folder.name, folder=folder, available=False,
                     error=f"model.json is not valid: {error}", example=example)


def holds_model(folder: Path) -> bool:
    """Whether a folder holds a model.json now. One that cannot be reached, such as a folder on a network drive that
    refuses access, does not."""
    try:
        return (Path(folder) / MODEL_FILE).is_file()
    except OSError:
        return False


def model_id(folder_name: str) -> str:
    """The id a model folder's name gives: in small letters, with a colon as a hyphen so that it never looks like
    the page's choice of an annotation set, and never the page's choice of a file's marks."""
    found = folder_name.lower().replace(SET_CHOICE_MARK, "-")
    return f"{found}-model" if found == RESERVED_ID else found


def list_models(models_dir: Path | None, added: list[Path] = ()) -> list[ModelSpec]:
    """Every model: the examples that ship with Inferra, the folders under models_dir, then added folders.

    A model's id is its folder name (see model_id); an added folder whose name is taken gets a short suffix
    made from its full path, so its id stays the same between starts.
    """
    folders: list[tuple[Path, bool]] = [(card.parent, True) for card in sorted(EXAMPLES_DIR.glob(f"*/{MODEL_FILE}"))]
    if models_dir and Path(models_dir).is_dir():
        folders += [(card.parent, False) for card in sorted(Path(models_dir).glob(f"*/{MODEL_FILE}"))]
    folders += [(Path(folder), False) for folder in added if holds_model(folder)]
    specs: dict[str, ModelSpec] = {}
    for folder, example in folders:
        found = model_id(folder.name)
        if found in specs:
            if specs[found].folder.resolve() == folder.resolve():
                continue  # the same folder listed twice
            where = folder.resolve().as_posix().encode("utf-8", "surrogatepass")  # a broken name has an id too
            found = f"{found}-{hashlib.sha1(where).hexdigest()[:4]}"
        try:
            specs[found] = read_spec(found, folder, example)
        except Exception as error:  # whatever is wrong with one model, the others are still listed
            specs[found] = _broken(found, folder, error, example)
    # Your own models first, the examples last
    return sorted(specs.values(), key=lambda spec: spec.example)


def _adapter_class(spec: ModelSpec) -> type:
    """The built-in ONNX runner, or the class that model.json names, imported from the file inside the model folder."""
    if spec.adapter == ONNX_ADAPTER:
        return OnnxModel
    file_name, _, class_name = spec.adapter.rpartition(":")
    module_name = "inferra_model_" + re.sub(r"\W", "_", spec.id)
    module_spec = importlib.util.spec_from_file_location(module_name, inside(spec.folder, file_name))
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return getattr(module, class_name)


def load_detector(spec: ModelSpec, device: str):
    """Create and load a model's detector. Raises RuntimeError when the model is not available."""
    if not spec.available:
        raise RuntimeError(spec.error or f"model {spec.id} is not available")
    detector = _adapter_class(spec)()
    load = getattr(detector, "load", None)
    if load is not None:
        takes = len(inspect.signature(load).parameters)
        load(spec.folder, device, dict(spec.options)) if takes >= 3 else load(spec.folder, device)
    return detector


def accepts_cancel(detector) -> bool:
    """True when the detector's detect() takes a cancel callback, so a run can stop part way."""
    return "cancel" in inspect.signature(detector.detect).parameters
