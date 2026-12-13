"""`inferra model check <model folder> --pictures <folder> --out <file> [--device auto|cuda|cpu]`: load a model folder
as Inferra loads it for display, run it on every PNG picture of a folder, each whole, and write what it finds.

An exporter uses it to check a packaged model before keeping it (docs/export-contract.md, section 6). The exit code
says whose fault a failure is: 2 when the model is refused, so the exporter drops it, and 1 when the check could not
run, such as a picture that cannot be read or a library that is not installed, so it may try again. Either way the
reason is one line on the error stream and no output file is left. The command reads the model and the pictures
where they are and writes nothing but the output file; it loads none of the server's code.
"""

from __future__ import annotations

import json
import logging
import math
import sys
from pathlib import Path

from inferra import __version__
from inferra.command_line import FAILURE, REFUSED, SUCCESS, Arguments, WrongArguments
from inferra.onnx.settings import INSTALL
from inferra.plugins import MODEL_FILE, ModelSpec, load_detector, model_id, read_spec
from inferra.safe_write import write_text_safely

log = logging.getLogger(__name__)

OUTPUT_FORMAT = 1  # the format of the output file, in the contract's section 6
LABELS_FORMAT = 2  # the format of the output file for a model whose card declares outputs, which adds labels
DEVICES = ("auto", "cuda", "cpu")


class Stop(Exception):
    """The check stops: code is the exit code, and the message the one-line reason."""

    def __init__(self, code: int, reason: str):
        super().__init__(" ".join(str(reason).split()))
        self.code = code


def _parser() -> Arguments:
    """The command's arguments: the model folder, the pictures folder, the output file and the device."""
    parser = Arguments(prog="inferra model check", description="Check a model folder as Inferra would run it.",
                       allow_abbrev=False)
    parser.add_argument("folder", type=Path, help="the model folder, holding model.json")
    parser.add_argument("--pictures", type=Path, required=True, help="a folder of PNG pictures, each run whole")
    parser.add_argument("--out", type=Path, required=True, help="the output file the objects found are written to")
    parser.add_argument("--device", choices=DEVICES, default="auto", help="auto, cuda or cpu, as when Inferra starts")
    return parser


def _out_in(argv: list[str]) -> Path | None:
    """The output file the arguments name, found before they are checked, so that an earlier run's file is removed
    even when the arguments are wrong."""
    for index, word in enumerate(argv):
        if word == "--out" and index + 1 < len(argv):
            return Path(argv[index + 1])
        if word.startswith("--out="):
            return Path(word[len("--out="):])
    return None


def _clear(out: Path) -> None:
    """Remove an output file an earlier run left, before anything can fail. Raises Stop 1 for a folder in its place."""
    if out.is_dir():
        raise Stop(FAILURE, f"the output path {out} is a folder")
    try:
        out.unlink(missing_ok=True)
    except OSError as error:
        raise Stop(FAILURE, f"the output file {out} from an earlier run cannot be removed: {error}") from None


def _pictures(folder: Path) -> list[Path]:
    """The PNG files directly in the folder, in name order. Raises Stop 1 when there is none or no folder."""
    if not folder.is_dir():
        raise Stop(FAILURE, f"the pictures folder {folder} does not exist")
    found = sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".png"),
                   key=lambda p: (p.name.casefold(), p.name))
    if not found:
        raise Stop(FAILURE, f"the pictures folder {folder} holds no PNG file")
    return found


def _computer_fault(error: BaseException) -> Stop | None:
    """Stop 1 for a failure of this computer rather than of the model: a module or library that is not installed,
    or memory that ran out; None for any other error."""
    if isinstance(error, ModuleNotFoundError):
        return Stop(FAILURE, f"a library the model needs is not installed: {error.name or error}")
    if isinstance(error, MemoryError):
        return Stop(FAILURE, "the computer ran out of memory")
    if isinstance(error, RuntimeError) and str(error) == INSTALL:
        return Stop(FAILURE, INSTALL)
    return None


def _spec(folder: Path) -> ModelSpec:
    """The model's card as Inferra reads it for its list. Raises Stop 2 for a model that is refused, and Stop 1 when
    its runner is not installed."""
    if not (folder / MODEL_FILE).is_file():
        raise Stop(REFUSED, f"{folder} holds no {MODEL_FILE}")
    try:
        spec = read_spec(model_id(folder.name), folder)
    except (ValueError, KeyError, TypeError, OSError) as error:
        raise Stop(REFUSED, f"{MODEL_FILE} is not valid: {error}") from None
    if not spec.available:
        raise Stop(FAILURE if spec.error == INSTALL else REFUSED, spec.error)
    return spec


def _load(spec: ModelSpec, device: str):
    """The loaded model. Raises Stop."""
    from inferra.__main__ import pick_device

    try:
        return load_detector(spec, pick_device(device))
    except Exception as error:
        raise _computer_fault(error) or Stop(REFUSED, f"the model failed while it loaded: {error}") from None


def _opened(path: Path):
    """The picture opened as Inferra opens it, decoded whole first. Raises Stop 1 when it cannot be read."""
    from PIL import Image

    from inferra.media import open_media

    try:
        with Image.open(path) as picture:
            picture.load()
        return open_media(path)
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise Stop(FAILURE, f"the picture {path.name} cannot be read: {error}") from None
    except MemoryError:
        raise Stop(FAILURE, "the computer ran out of memory") from None


def _run_whole(source, detector, spec: ModelSpec, name: str) -> dict:
    """One picture's entry: the objects found on it run as one region that covers it, the run's warnings, and
    for a model whose card declares outputs the labels it gave and, when it gave them, its numbers and each map of
    its areas and each of its heat maps as a PNG."""
    from inferra.area_results import packed
    from inferra.detection import detect_region
    from inferra.heat_maps import packed_heat

    try:
        found = detect_region(source, detector, spec, 0, 0, source.width, source.height, max_pixels=math.inf)
    except Exception as error:
        raise _computer_fault(error) or Stop(REFUSED, f"the model failed on {name}: {error}") from None
    entry = {"picture": name, "objects": found["objects"], "warnings": found["warnings"]}
    if not _declares_outputs(spec):
        return entry
    # A model's areas are written whole, every pixel as the model gave it, for an exporter to compare
    areas = {output: packed(held, side=None) for output, held in found.get("areas", {}).items()}
    heat = {output: packed_heat(held, side=None) for output, held in found.get("heat", {}).items()}
    return {**entry, "labels": found.get("labels", {}), **({"areas": areas} if areas else {}),
            **({"numbers": found["numbers"]} if "numbers" in found else {}),
            **({"landmarks": found["landmarks"]} if "landmarks" in found else {}), **({"heat": heat} if heat else {})}


def _declares_outputs(spec: ModelSpec) -> bool:
    """Whether the model's card declares outputs, of a kind this Inferra shows or not: its check is then format 2."""
    return bool(spec.outputs or spec.skipped)


def _checked(args) -> dict:
    """The output of the check, every picture run. Raises Stop."""
    pictures = _pictures(Path(args.pictures))
    spec = _spec(Path(args.folder))
    detector = _load(spec, args.device)
    entries = []
    for path in pictures:
        source = _opened(path)
        try:
            entries.append(_run_whole(source, detector, spec, path.name))
        finally:
            close = getattr(source, "close", None)
            if close is not None:
                close()
    model = {"name": spec.name, "classes": list(spec.classes)}
    labelled = _declares_outputs(spec)
    if labelled:  # a model without outputs keeps the format 1 output an exporter already reads
        model = {**model, "outputs": [output.to_json() for output in spec.outputs]}
    return {"format": LABELS_FORMAT if labelled else OUTPUT_FORMAT, "inferra": __version__, "model": model,
            "pictures": entries}


def run(argv: list[str]) -> tuple[int, str]:
    """Run the check on its arguments and return the exit code and the reason ("" on success). No compiled copy of
    a model's Python file is written while it runs, so the model folder stays as it was."""
    writes = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        return _run(argv)
    finally:
        sys.dont_write_bytecode = writes


def _run(argv: list[str]) -> tuple[int, str]:
    """run, with compiled copies already switched off."""
    out = _out_in(argv)
    try:
        if out is not None:
            _clear(out)
    except Stop as stop:
        return stop.code, str(stop)
    try:
        args = _parser().parse_args(argv)
    except WrongArguments as error:
        return FAILURE, str(error)
    except SystemExit as stop:  # --help printed the help and asked to stop
        return (stop.code if isinstance(stop.code, int) else FAILURE), ""
    try:
        output = _checked(args)
        write_text_safely(Path(args.out), json.dumps(output, ensure_ascii=False, indent=1))
    except Stop as stop:
        return stop.code, str(stop)
    except OSError as error:
        return FAILURE, " ".join(f"the output file {args.out} cannot be written: {error}".split())
    except Exception as error:  # anything else is a failure of the check, with the traceback on the error stream
        log.exception("the model check failed")
        return FAILURE, " ".join(str(error).split()) or type(error).__name__
    return SUCCESS, ""


def main(argv: list[str]) -> int:
    """Run the check, say the reason of a failure on the error stream, and return the exit code."""
    code, reason = run(argv)
    if reason:
        print(reason, file=sys.stderr)
    return code
