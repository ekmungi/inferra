"""Hand-over folders and the projects made from them, for the tests of the project command and format 3."""

import json
from collections.abc import Callable
from pathlib import Path

from conftest import small_picture, write_model
from inferra.handover_record import Handover
from inferra.project_file import Entries, Project, write_project


def write_handover_project(folder: Path, code: str, record: Handover, name: str = "Plates") -> Path:
    """Make folder hold a format 3 project file with record, and the empty images/ and annotations/ folders.

    Returns the folder.
    """
    folder = Path(folder)
    for sub in ("images", "annotations"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    write_project(Project(folder, code, name, internal=Entries(images=("images/",)), handover=record))
    return folder


def make_handover(root: Path, pictures: int = 3, models: tuple[str, ...] = ("unet",), packaged: bool = True,
                  name: str = "Plaque study: plates", export_id: str = "plaque-study-plates-k3x9q2") -> Path:
    """Build root/exports/inferra/, a hand-over folder as an exporter writes it, and its model folders.

    The manifest has revision "a" * 64; each picture is a small PNG with a case file that says, for every model,
    seen "not seen" and used_as "test", and a marks file with one point of class "plaque". Each model folder,
    root/exports/models/<id>, holds a model.json that Inferra reads. Returns the hand-over folder.
    """
    handover = Path(root) / "exports" / "inferra"
    entries, gt_files = [], []
    for n in range(1, pictures + 1):
        stem = f"plate-{n:02d}"
        picture = small_picture(handover / "images" / f"{stem}.png")
        case = {"source": "plates-2025", "split": "test", "licence": "CC BY 4.0", "note": "",
                "seen": {m: "not seen" for m in models}, "used_as": {m: "test" for m in models}}
        (handover / "images" / f"{stem}.case.json").write_text(json.dumps(case), encoding="utf-8")
        marks = {"picture": f"{stem}.png", "note": "", "distance": 10, "marks": [{"x": 5.0, "y": 4.0, "cls": "plaque"}]}
        (handover / "ground-truth").mkdir(parents=True, exist_ok=True)
        (handover / "ground-truth" / f"{stem}.marks.json").write_text(json.dumps(marks), encoding="utf-8")
        entries.append({"name": f"{stem}.png", "file": f"images/{stem}.png", "case_file": f"images/{stem}.case.json",
                        "case_sha256": "b" * 64, "size": picture.stat().st_size, "sha256": "c" * 64,
                        "dataset": "plates-2025", "width": 20, "height": 10})
        gt_files.append({"file": f"ground-truth/{stem}.marks.json", "sha256": "d" * 64})
    for model in models:
        write_model(handover.parent / "models" / model, {"adapter": "detector.py:Detector", "classes": ["plaque"]},
                    "class Detector: pass")
    manifest = {"format": 1, "folder_format": 1, "export_id": export_id, "revision": "a" * 64,
                "built": "2026-12-09T15:00:00Z", "producer": "test-exporter 1.0", "project": "Plaque study",
                "target": "plates", "name": name, "split": "test", "pictures": entries,
                "ground_truth": {"folder": "ground-truth", "format": "marks", "classes": ["plaque"], "files": gt_files},
                "licences": [{"dataset": "plates-2025", "licence": "CC BY 4.0", "source": "https://example.org/plates"}],
                "models": [{"id": m, "folder": f"../models/{m}", "packaged": packaged, "seen": "not seen",
                            "run_id": None, "revision": "e" * 64} for m in models],
                "exporter": {"inputs": "f" * 64}}
    (handover / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return handover


def change_manifest(folder: Path, edit: Callable[[dict], None]) -> None:
    """Read the hand-over folder's manifest, let edit change it in place, and write it back."""
    path = Path(folder) / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    edit(manifest)
    path.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")


def make_label_handover(root: Path, truth: tuple[str, ...] = ("cat", "cat", "dog", "dog"),
                        answers: dict[str, tuple[str | None, ...]] | None = None, output: str = "animal",
                        classes: tuple[str, ...] = ("dog", "cat"), runnable: tuple[str, ...] = (),
                        export_id: str = "pets-k3x9q2", name: str = "Pets") -> Path:
    """Build root/exports/inferra/, a format 2 hand-over folder of a classification project.

    Picture n is pet-NN.png with the reference label truth[n] for the output (None for a picture without one) and
    no objects. answers gives, for each model id, its answered class per picture (None for a picture without an
    answer); the answer of picture n has the confidence 0.9 - n / 100. A model named in runnable also has a model
    folder; the others have "folder": null. Returns the hand-over folder.
    """
    answers = {"exp-001-run-001": ("cat", "dog", "dog", "dog")} if answers is None else answers
    handover = Path(root) / "exports" / "inferra"
    entries, gt_files, answer_files = [], [], {model: [] for model in answers}
    for n, reference in enumerate(truth):
        stem = f"pet-{n + 1:02d}"
        picture = small_picture(handover / "images" / f"{stem}.png")
        case = {"source": "pets-2026", "split": "validation", "licence": "CC BY 4.0", "note": "",
                "seen": {m: "seen" for m in answers}, "used_as": {m: "validation" for m in answers}}
        (handover / "images" / f"{stem}.case.json").write_text(json.dumps(case), encoding="utf-8")
        marks = {"picture": f"{stem}.png", "note": "", "distance": 10, "marks": [],
                 **({"labels": {output: {"cls": reference}}} if reference is not None else {})}
        (handover / "ground-truth").mkdir(parents=True, exist_ok=True)
        (handover / "ground-truth" / f"{stem}.marks.json").write_text(json.dumps(marks), encoding="utf-8")
        entries.append({"name": f"{stem}.png", "file": f"images/{stem}.png", "case_file": f"images/{stem}.case.json",
                        "case_sha256": "b" * 64, "size": picture.stat().st_size, "sha256": "c" * 64,
                        "dataset": "pets-2026", "width": 20, "height": 10})
        gt_files.append({"file": f"ground-truth/{stem}.marks.json", "sha256": "d" * 64})
        for model, given in answers.items():
            if given[n] is None:
                continue
            score = round(0.9 - n / 100, 2)
            answer = {"picture": f"{stem}.png", "marks": [],
                      "labels": {output: {"cls": given[n], "score": score, "scores": {given[n]: score}}}}
            (handover / "answers" / model).mkdir(parents=True, exist_ok=True)
            (handover / "answers" / model / f"{stem}.marks.json").write_text(json.dumps(answer), encoding="utf-8")
            answer_files[model].append({"file": f"answers/{model}/{stem}.marks.json", "sha256": "9" * 64})
    declared = [{"name": output, "kind": "label", "classes": list(classes)}]
    for model in runnable:
        write_model(handover.parent / "models" / model, {"adapter": "detector.py:Detector", "classes": ["pet"]},
                    "class Detector: pass")
    models = [{"id": m, "folder": f"../models/{m}" if m in runnable else None, "packaged": False, "seen": "seen",
               "run_id": "exp-001-run-001", "revision": "e" * 64,
               "answers": {"folder": f"answers/{m}", "outputs": declared, "files": answer_files[m]}} for m in answers]
    manifest = {"format": 2, "folder_format": 2, "export_id": export_id, "revision": "a" * 64,
                "built": "2026-12-13T15:00:00Z", "producer": "test-exporter 2.0", "project": "Pets",
                "target": None, "name": name, "split": "validation", "pictures": entries,
                "ground_truth": {"folder": "ground-truth", "format": "marks", "classes": [], "outputs": declared,
                                 "files": gt_files},
                "licences": [{"dataset": "pets-2026", "licence": "CC BY 4.0", "source": "https://example.org/pets"}],
                "models": models, "exporter": {"inputs": "f" * 64}}
    (handover / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return handover


def make_kind_handover(root: Path, outputs: list[dict], truth: list[dict], answers: list[dict | None],
                       model: str = "exp-001-run-001", name: str = "Pictures") -> Path:
    """Build a format 2 hand-over folder whose pictures hold results of any kind.

    outputs is what the reference and the model's stored answers both declare; truth[n] holds the keys that picture
    n's reference marks file gets beside its empty list of marks, and answers[n] those of the model's stored answer,
    None for a picture without one. Returns the hand-over folder.
    """
    nothing = tuple(None for _ in truth)
    handover = make_label_handover(root, truth=nothing, answers={model: nothing}, name=name, export_id="kinds-k3x9q2")
    files = []
    (handover / "answers" / model).mkdir(parents=True, exist_ok=True)
    for n, (reference, answer) in enumerate(zip(truth, answers), 1):
        stem = f"pet-{n:02d}"
        base = {"picture": f"{stem}.png", "marks": []}
        (handover / "ground-truth" / f"{stem}.marks.json").write_text(json.dumps({**base, **reference}), encoding="utf-8")
        if answer is not None:
            (handover / "answers" / model / f"{stem}.marks.json").write_text(json.dumps({**base, **answer}), encoding="utf-8")
            files.append({"file": f"answers/{model}/{stem}.marks.json", "sha256": "9" * 64})

    def declare(manifest: dict) -> None:
        """Let the reference and the model declare the outputs."""
        manifest["ground_truth"]["outputs"] = outputs
        manifest["models"][0]["answers"].update(outputs=outputs, files=files)

    change_manifest(handover, declare)
    return handover
