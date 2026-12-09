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
