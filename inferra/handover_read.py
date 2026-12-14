"""Reading and checking a hand-over folder before the project command writes anything.

A hand-over folder (docs/export-contract.md, sections 2 and 3) holds manifest.json, the pictures with their case
files, and the marks files of the reference standard; its models sit in folders the manifest names. read_handed
runs the checks in the contract's order and raises Refusal, whose message is the plain reason, at the first one
that fails: the folder, the manifest and its field types, the limits and names, the pictures, the ground truth,
the files, and the model folders. It reads files and their sizes only: it computes no checksum and writes nothing.

Format 2 of the manifest and the folder adds named outputs to the ground truth (inferra.outputs) and, for a model,
stored answers: a folder inside the hand-over folder with one marks file per picture, written from what the
model's own run saved. A model with stored answers may have no model folder. A format 1 folder is read as before.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

from inferra.case_files import CASE_SUFFIX, sidecar
from inferra.handover_record import EXPORT_ID, is_model_id
from inferra.json_files import read_json
from inferra.outputs import Output, read_outputs
from inferra.plugins import MODEL_FILE, read_spec
from inferra.projects import ENTRIES_MAX

MANIFEST = "manifest.json"
MANIFEST_FORMAT = 2  # the highest manifest format this Inferra reads
FOLDER_FORMAT = 2  # the highest hand-over folder format this Inferra reads
OUTPUTS_FORMAT = 2  # the manifest and folder format from which outputs and stored answers may appear
ANSWERS_FOLDER = "answers"  # a model's stored answers are in answers/<model id>/ of the hand-over folder
NAME_MAX = 60  # characters in the name Inferra shows
CLASS_MAX = 80  # characters in a class name, as a marks file allows
NAMED_MAX = 5  # missing or changed files named in one refusal; the rest are counted
REVISION = re.compile(r"[0-9a-fA-F]{64}")  # read in either case, and kept in lowercase, as the record stores it
REBUILT = "this export is being rebuilt, or a rebuild stopped; run the export again"
SYNCING = "a folder on Google Drive may still be syncing; let it finish syncing and run the command again"


class Refusal(Exception):
    """The hand-over folder is refused; the message is the reason in plain words."""


@dataclass(frozen=True)
class Picture:
    """A picture of the hand-over folder: its name, which is its file name, and its full path."""

    name: str
    path: Path


@dataclass(frozen=True)
class Model:
    """A model the manifest names: its id, the full path of its folder, and whether the exporter checked it. The
    folder is None for a model that has only stored answers."""

    id: str
    folder: Path | None
    packaged: bool


@dataclass(frozen=True)
class Answers:
    """A model's stored answers: the model's id, the folder of its marks files, the outputs they hold, the files
    the manifest lists, and the classes of the objects the files hold, () when they hold none."""

    model: str
    folder: Path
    outputs: tuple[Output, ...]
    files: tuple[Path, ...]
    classes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Handed:
    """A hand-over folder that passed every check, with every path resolved."""

    folder: Path
    export_id: str
    revision: str
    name: str
    pictures: tuple[Picture, ...]
    marks_folder: Path
    marks_files: tuple[Path, ...]
    classes: tuple[str, ...]
    models: tuple[Model, ...]
    outputs: tuple[Output, ...] = ()  # the ground truth's named outputs of a kind this Inferra shows
    answers: tuple[Answers, ...] = ()  # the stored answers, one entry per model that has them
    skipped: tuple[str, ...] = ()  # one sentence for each output of a kind this Inferra does not show


def _whole(v: object) -> bool:
    """A whole number; JSON true and false read as numbers in Python, and 1234.0 is not whole here."""
    return type(v) is int


def _filled(v: object) -> bool:
    """Text that is not empty."""
    return isinstance(v, str) and v != ""


# For each part of the manifest: field -> (required, check, what the value must be). Section 3 of the contract
# lists the fields. A field the command does not use is checked only when it is there; "exporter" belongs to the
# exporter alone and is never read; a key the contract does not list is ignored.
_TEXT = (lambda v: isinstance(v, str), "text")
_FILLED = (_filled, "text that is not empty")
_WHOLE = (_whole, "a whole number")
_LIST = (lambda v: isinstance(v, list), "a list")
_OBJECT = (lambda v: isinstance(v, dict), "an object")
_TEXTS = (lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v), "a list of text")
_TOP = {"format": (True, *_WHOLE), "folder_format": (True, *_WHOLE), "export_id": (True, *_TEXT),
        "revision": (True, *_TEXT), "name": (True, *_TEXT), "pictures": (True, *_LIST),
        "ground_truth": (True, *_OBJECT), "models": (True, *_LIST), "built": (False, *_TEXT),
        "producer": (False, *_TEXT), "project": (False, *_TEXT), "split": (False, *_TEXT),
        "target": (False, lambda v: v is None or isinstance(v, str), "text or null"), "licences": (False, *_LIST)}
_PICTURE = {"name": (True, *_FILLED), "file": (True, *_FILLED), "case_file": (True, *_FILLED),
            "size": (True, *_WHOLE), "case_sha256": (False, *_TEXT), "sha256": (False, *_TEXT),
            "dataset": (False, *_TEXT), "width": (False, *_WHOLE), "height": (False, *_WHOLE)}
_GROUND_TRUTH = {"folder": (True, *_FILLED), "classes": (True, *_TEXTS), "files": (True, *_LIST),
                 "format": (False, lambda v: v == "marks", 'the label "marks"'), "area_files": (False, *_LIST), "heat_files": (False, *_LIST)}
_MARKS_FILE = {"file": (True, *_FILLED), "sha256": (False, *_TEXT)}
_MODEL = {"id": (True, *_TEXT), "folder": (True, lambda v: v is None or _filled(v), "text that is not empty, or null"),
          "packaged": (True, lambda v: type(v) is bool, "true or false"),
          "seen": (False, *_TEXT), "run_id": (False, lambda v: v is None or isinstance(v, str), "text or null"),
          "revision": (False, *_TEXT), "answers": (False, *_OBJECT)}
_ANSWERS = {"folder": (True, *_FILLED), "outputs": (True, *_LIST), "files": (True, *_LIST), "classes": (False, *_TEXTS),
            "area_files": (False, *_LIST), "heat_files": (False, *_LIST)}
_LICENCE = {"dataset": (False, *_TEXT), "licence": (False, *_TEXT), "source": (False, *_TEXT)}


def _check_fields(raw: object, table: dict[str, tuple[bool, Callable[[object], bool], str]], where: str) -> dict:
    """raw, when it is an object whose fields pass table. Raises Refusal naming where and the field otherwise."""
    if not isinstance(raw, dict):
        raise Refusal(f"{where} must be an object")
    for name, (required, check, what) in table.items():
        if name not in raw:
            if required:
                raise Refusal(f"{where} has no {name}")
        elif not check(raw[name]):
            raise Refusal(f"{where}: {name} must be {what}")
    return raw


def _manifest(folder: Path) -> dict:
    """The manifest, with its formats and every field's type checked (check 3.2). Raises Refusal otherwise."""
    try:
        manifest = read_json(folder / MANIFEST, whole_text=True)
    except (OSError, ValueError):
        raise Refusal(REBUILT) from None
    if not isinstance(manifest, dict):
        raise Refusal(REBUILT)
    # The formats come before every other field, because a later format may rename the others
    for key, label, reads, known in (("format", "manifest format", "format", MANIFEST_FORMAT),
                                     ("folder_format", "folder format", "folder format", FOLDER_FORMAT)):
        found = manifest.get(key)
        if not _whole(found) or found < 1:
            raise Refusal(f"the manifest's {key} must be a whole number of 1 or more")
        if found > known:
            raise Refusal(f"this hand-over folder is {label} {found}; this Inferra reads {reads} {known}; update Inferra")
    _check_fields(manifest, _TOP, "the manifest")
    if not REVISION.fullmatch(manifest["revision"]):
        raise Refusal("the manifest's revision must be 64 hexadecimal characters")
    for n, entry in enumerate(manifest["pictures"], 1):
        _check_fields(entry, _PICTURE, f"picture {n} of the manifest")
    _check_fields(manifest["ground_truth"], _GROUND_TRUTH, "the manifest's ground_truth")
    for n, entry in enumerate(manifest["ground_truth"]["files"], 1):
        _check_fields(entry, _MARKS_FILE, f"ground-truth file {n} of the manifest")
    for n, entry in enumerate(manifest["models"], 1):
        _check_fields(entry, _MODEL, f"model {n} of the manifest")
        if "answers" in entry:
            _check_fields(entry["answers"], _ANSWERS, f"the answers of model {n} of the manifest")
            for m, file in enumerate(entry["answers"]["files"], 1):
                _check_fields(file, _MARKS_FILE, f"answers file {m} of model {n} of the manifest")
    _format_2_parts(manifest)
    for n, entry in enumerate(manifest.get("licences", []), 1):
        _check_fields(entry, _LICENCE, f"licence {n} of the manifest")
    return manifest


def _format_2_parts(manifest: dict) -> None:
    """Refuse a manifest that says it is format 1 and holds a part only format 2 has, because a reader of format 1
    would pass over that part without a word."""
    if min(manifest["format"], manifest["folder_format"]) >= OUTPUTS_FORMAT:
        return
    models = manifest["models"]
    part = ("stored answers" if any("answers" in m for m in models) else
            "a model without a folder" if any(m["folder"] is None for m in models) else
            "outputs" if "outputs" in manifest["ground_truth"] else "")
    if part:
        raise Refusal(f"the manifest says format {manifest['format']} and folder format {manifest['folder_format']} "
                      f"but holds {part}; {part} need manifest format {OUTPUTS_FORMAT} and folder format "
                      f"{OUTPUTS_FORMAT}")


def _limits(manifest: dict) -> None:
    """Check 3.3: the list sizes, the name, the export id, the classes and the model ids. Raises Refusal."""
    pictures, models, classes = manifest["pictures"], manifest["models"], manifest["ground_truth"]["classes"]
    if not pictures:
        raise Refusal("the manifest lists no pictures")
    for what, items in (("pictures", pictures), ("models", models), ("classes", classes)):
        if len(items) > ENTRIES_MAX:
            raise Refusal(f"the manifest lists {len(items)} {what}; a project holds at most {ENTRIES_MAX}")
    answered = sum("answers" in entry for entry in models)
    if answered > ENTRIES_MAX - 1:  # the reference set takes one of a project's annotation sets
        raise Refusal(f"the manifest gives {answered} models stored answers; a project holds at most "
                      f"{ENTRIES_MAX - 1} sets of them beside the reference set")
    if len(manifest["name"]) > NAME_MAX:
        raise Refusal(f"the manifest's name is {len(manifest['name'])} characters long; at most {NAME_MAX} are allowed")
    if not EXPORT_ID.fullmatch(manifest["export_id"]):
        raise Refusal(f'the export id "{manifest["export_id"][:100]}" must be lowercase letters, digits and hyphens, '
                      "at most 80 characters")
    for name in classes:
        if len(name) > CLASS_MAX:
            raise Refusal(f'the class "{name[:40]}..." is longer than {CLASS_MAX} characters')
    ids: set[str] = set()
    for entry in models:
        model_id = entry["id"]
        if not is_model_id(model_id):
            raise Refusal(f'model id "{model_id[:100]}" breaks the rule for model ids: lowercase letters, digits, dots, '
                          'hyphens and underscores, at most 80 characters, starting with a letter or digit, never "marks"')
        if model_id in ids:
            raise Refusal(f'model id "{model_id}" appears twice in the manifest')
        ids.add(model_id)


def _inside(folder: Path, relative: str, what: str) -> Path:
    """The full path that relative leads to from folder. Raises Refusal when it leads outside folder."""
    path = (folder / relative).resolve()
    if not path.is_relative_to(folder):
        raise Refusal(f'{what} "{relative}" leads outside the hand-over folder')
    return path


def _pictures(folder: Path, entries: list[dict]) -> tuple[Picture, ...]:
    """Check 3.4: each picture inside the folder, named after its file, with its case file beside it, and no two
    names differing only in capitals or Unicode form. Raises Refusal."""
    pictures, names = [], {}
    for entry in entries:
        name, path = entry["name"], _inside(folder, entry["file"], "the picture")
        # The manifest's own text, because resolving on Windows gives the capitals of a file already on disk
        if Path(entry["file"]).name != name:
            raise Refusal(f'picture "{name}" is not the file name of its file "{entry["file"]}"; '
                          "Inferra names a picture after its file")
        if _inside(folder, entry["case_file"], "the case file") != sidecar(path, CASE_SUFFIX):
            raise Refusal(f'the case file "{entry["case_file"]}" of picture "{name}" is not beside it; Inferra reads '
                          f'it from "{sidecar(path, CASE_SUFFIX).name}" in the same folder')
        key = unicodedata.normalize("NFC", name).casefold()
        if key in names:
            first = names[key]
            raise Refusal(f'the picture "{name}" is listed twice' if first == name else
                          f'the pictures "{first}" and "{name}" differ only in capitals or Unicode form; a project '
                          "cannot hold both")
        names[key] = name
        pictures.append(Picture(name, path))
    return tuple(pictures)


def _missing(manifest: dict, pictures: tuple[Picture, ...], marks: tuple[Path, ...],
             answers: tuple[Answers, ...] = ()) -> None:
    """Check 3.6: every listed picture, case file, marks file and answers file is there, and each picture has its
    size."""
    wrong = []
    for entry, picture in zip(manifest["pictures"], pictures):
        if not picture.path.is_file() or picture.path.stat().st_size != entry["size"]:
            wrong.append(entry["file"])
        if not sidecar(picture.path, CASE_SUFFIX).is_file():
            wrong.append(entry["case_file"])
    wrong += [entry["file"] for entry, path in zip(manifest["ground_truth"]["files"], marks) if not path.is_file()]
    listed = {entry["id"]: entry["answers"]["files"] for entry in manifest["models"] if "answers" in entry}
    for found in answers:
        wrong += [entry["file"] for entry, path in zip(listed[found.model], found.files) if not path.is_file()]
    if wrong:
        more = f" and {len(wrong) - NAMED_MAX} more" if len(wrong) > NAMED_MAX else ""
        count = "1 file is" if len(wrong) == 1 else f"{len(wrong)} files are"
        raise Refusal(f"{count} missing or of another size: {', '.join(wrong[:NAMED_MAX])}{more}; {SYNCING}")


def _models(folder: Path, entries: list[dict]) -> tuple[Model, ...]:
    """Check 3.7: each model folder is relative to the hand-over folder, and may lead anywhere. Raises Refusal
    for a full path, on Windows or elsewhere; whether the folder is there is readable_models' question."""
    models = []
    for entry in entries:
        text = entry["folder"]
        if text is None:
            if "answers" not in entry:
                raise Refusal(f'model "{entry["id"]}" has neither a folder nor stored answers')
            if entry["packaged"]:
                raise Refusal(f'model "{entry["id"]}" has no folder, so its packaged must be false')
            models.append(Model(entry["id"], None, entry["packaged"]))
            continue
        if PureWindowsPath(text).anchor or PurePosixPath(text).is_absolute():
            raise Refusal(f'model "{entry["id"]}": its folder "{text}" is a full path; the manifest gives each model '
                          "folder relative to the hand-over folder")
        models.append(Model(entry["id"], (folder / text).resolve(), entry["packaged"]))
    return tuple(models)


def _outputs(raw: object, where: str, holder: str) -> tuple[tuple[Output, ...], tuple[str, ...]]:
    """The outputs declared at where, and one sentence for each that this Inferra does not show. Raises Refusal
    for a list that is not valid."""
    try:
        known, skipped = read_outputs(raw, where)
    except ValueError as error:
        raise Refusal(str(error)) from None
    return known, tuple(f"{holder} the output {what}, which this Inferra does not show" for what in skipped)


def _answers(folder: Path, entries: list[dict]) -> tuple[tuple[Answers, ...], tuple[str, ...]]:
    """Each model's stored answers, with every path inside the hand-over folder and every file inside the model's
    answers folder, and the sentences for the outputs skipped. Raises Refusal."""
    found, skipped = [], []
    for entry in entries:
        if "answers" not in entry:
            continue
        model, raw = entry["id"], entry["answers"]
        where = _inside(folder, raw["folder"], f'the answers folder of model "{model}"')
        # One fixed place for each model, so that no two models share answers and no answers are another set's files
        if where != (folder / ANSWERS_FOLDER / model).resolve():
            raise Refusal(f'the answers folder "{raw["folder"]}" of model "{model}" is not "{ANSWERS_FOLDER}/{model}"; '
                          "a model's stored answers are in the folder named after it")
        outputs, passed = _outputs(raw["outputs"], f'the answers of model "{model}"',
                                   f'the stored answers of model "{model}" hold')
        files = []
        for listed in raw["files"]:
            path = _inside(folder, listed["file"], "the answers file")
            if path.parent != where:
                raise Refusal(f'the answers file "{listed["file"]}" of model "{model}" is not in the model\'s answers '
                              f'folder "{raw["folder"]}"')
            files.append(path)
        classes = raw.get("classes", [])
        long = next((name for name in classes if len(name) > CLASS_MAX), None)
        if long is not None or len(classes) > ENTRIES_MAX:
            raise Refusal(f'the answers of model "{model}": ' + (f'the class "{long[:40]}..." is longer than {CLASS_MAX} '
                          "characters" if long is not None else f"more than {ENTRIES_MAX} classes are listed"))
        found.append(Answers(model, where, outputs, tuple(files), tuple(classes)))
        skipped += passed
    return tuple(found), tuple(skipped)


def _map_files(folder: Path, manifest: dict, marks_folder: Path, answers: tuple[Answers, ...], key: str, word: str) -> None:
    """The map files the manifest lists under key, "area_files" or "heat_files", which a message calls word: each lies
    in the folder of the marks files that name it, the ground truth's or a model's answers folder, and is there.
    Raises Refusal otherwise."""
    listed = [(marks_folder, manifest["ground_truth"].get(key, []), "the ground truth")]
    by_model = {entry["id"]: entry["answers"].get(key, []) for entry in manifest["models"] if "answers" in entry}
    listed += [(found.folder, by_model[found.model], f'the answers of model "{found.model}"') for found in answers]
    missing = []
    for where, entries, what in listed:
        for n, entry in enumerate(entries, 1):
            _check_fields(entry, _MARKS_FILE, f"{word} file {n} of {what}")
            path = _inside(folder, entry["file"], f"the {word} file")
            if path.parent != where:
                raise Refusal(f'the {word} file "{entry["file"]}" of {what} is not beside the marks files that name it')
            if not path.is_file():
                missing.append(entry["file"])
    if missing:
        more = f" and {len(missing) - NAMED_MAX} more" if len(missing) > NAMED_MAX else ""
        count = f"1 {word} file is" if len(missing) == 1 else f"{len(missing)} {word} files are"
        raise Refusal(f"{count} missing: {', '.join(missing[:NAMED_MAX])}{more}; {SYNCING}")


def read_handed(folder: Path) -> Handed:
    """The hand-over folder at folder, read and checked in the contract's order. Raises Refusal at the first fault."""
    folder = Path(folder).resolve()
    if not folder.is_dir():
        raise Refusal(f"the hand-over folder {folder} is not available on this computer")
    manifest = _manifest(folder)
    _limits(manifest)
    pictures = _pictures(folder, manifest["pictures"])
    truth = manifest["ground_truth"]
    marks_folder = _inside(folder, truth["folder"], "the ground-truth folder")
    marks = tuple(_inside(folder, entry["file"], "the ground-truth file") for entry in truth["files"])
    outputs, skipped = _outputs(truth.get("outputs", []), "the manifest's ground_truth", "the ground truth holds")
    answers, passed = _answers(folder, manifest["models"])
    models = _models(folder, manifest["models"])
    _missing(manifest, pictures, marks, answers)
    for key, word in (("area_files", "areas"), ("heat_files", "heat map")):
        _map_files(folder, manifest, marks_folder, answers, key, word)
    return Handed(folder=folder, export_id=manifest["export_id"], revision=manifest["revision"].lower(), name=manifest["name"],
                  pictures=pictures, marks_folder=marks_folder, marks_files=marks, classes=tuple(truth["classes"]),
                  models=models, outputs=outputs, answers=answers, skipped=skipped + passed)


def readable_models(handed: Handed) -> tuple[tuple[Model, ...], dict[str, str]]:
    """The models whose model.json Inferra reads, and for each one left out, the reason by its id. A model
    without a folder is in neither: it has only stored answers."""
    kept, left_out = [], {}
    for model in handed.models:
        if model.folder is None:  # stored answers only: nothing to run, and nothing to warn about
            continue
        if not model.folder.is_dir():
            left_out[model.id] = f"its folder {model.folder} is not available on this computer"
            continue
        if not (model.folder / MODEL_FILE).is_file():
            left_out[model.id] = f"its folder {model.folder} holds no {MODEL_FILE}"
            continue
        try:
            spec = read_spec(model.id, model.folder)
        except Exception as error:  # whatever is wrong with one model card, the other models are still read
            left_out[model.id] = f"its {MODEL_FILE} cannot be used: {error}"
            continue
        if spec.available:
            kept.append(model)
        else:
            left_out[model.id] = spec.error or "Inferra cannot use it"
    return tuple(kept), left_out
