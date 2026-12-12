"""`inferra model check`: a model folder loaded as Inferra loads it for display, run on whole pictures, with the
objects found written to one output file, and exit code 2 for a model at fault and 1 for a check that could not run.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from conftest import snapshot, write_model
from inferra import __version__
from inferra.model_check import run
from inferra.onnx import ADAPTER
from inferra.plugins import EXAMPLES_DIR

EXAMPLE = EXAMPLES_DIR / "blob-finder"
FIXED = """
class Detector:
    def load(self, folder, device):
        pass

    def detect(self, image):
        h, w = image.shape[:2]
        if image.mean() > 250:
            return []
        return [{"x": w / 2, "y": h / 3, "cls": "plaque", "score": 0.91234, "box": [1, 1, 5, 4]}]
"""


@pytest.fixture()
def pictures(tmp_path, demo_picture):
    """A folder with the demo picture, a white picture, and a file that is not a PNG."""
    folder = tmp_path / "pictures"
    folder.mkdir()
    shutil.copy(demo_picture, folder / "spots.png")
    Image.new("RGB", (30, 20), "white").save(folder / "blank.png")
    (folder / "notes.txt").write_text("not a picture", encoding="utf-8")
    return folder


def check(model, pictures, out, *more):
    """Run the command and return its exit code and reason."""
    return run([str(model), "--pictures", str(pictures), "--out", str(out), "--device", "cpu", *more])


def test_the_output_lists_the_objects_the_page_finds_on_the_whole_picture(client, tmp_path, pictures):
    model = shutil.copytree(EXAMPLE, tmp_path / "blob-finder")
    out = tmp_path / "check.json"
    assert check(model, pictures, out) == (0, "")
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["format"] == 1 and written["inferra"] == __version__
    assert written["model"] == {"name": "Spot finder (example, no AI)", "classes": ["dark spot", "light spot"]}
    assert [p["picture"] for p in written["pictures"]] == ["blank.png", "spots.png"]  # in name order, PNG only
    project = next(p["id"] for p in client.get("/api/projects").json() if p["name"] == "Demo")
    media = next(m for m in client.get("/api/media", params={"project": project}).json() if m["name"] == "images/spots.png")
    size = client.get(f"/api/media/{media['id']}").json()
    page = client.post("/api/detect", json={"media": media["id"], "model": "blob-finder", "x": 0, "y": 0,
                                            "w": size["width"], "h": size["height"]}).json()
    spots = next(p for p in written["pictures"] if p["picture"] == "spots.png")
    assert spots["objects"] and [{k: o[k] for k in c} for o, c in zip(page["objects"], spots["objects"])] == spots["objects"]
    assert len(page["objects"]) == len(spots["objects"]) and spots["warnings"] == page["warnings"]


def test_a_picture_is_run_whole_beyond_the_page_s_size_limit(tmp_path):
    model = write_model(tmp_path / "fixed", {"adapter": "detector.py:Detector", "classes": ["plaque"]}, FIXED)
    folder = tmp_path / "big"
    folder.mkdir()
    Image.new("RGB", (4500, 4000), "gray").save(folder / "plate.png")  # more than 4,096 x 4,096 pixels
    out = tmp_path / "check.json"
    assert check(model, folder, out) == (0, "")
    (picture,) = json.loads(out.read_text(encoding="utf-8"))["pictures"]
    assert picture["objects"] == [{"x": 2250.0, "y": 1333.33, "cls": "plaque", "score": 0.912, "box": [1.0, 1.0, 5.0, 4.0]}]


def test_the_model_and_picture_folders_are_unchanged_and_no_compiled_copy_is_written(tmp_path, pictures):
    model = write_model(tmp_path / "fixed", {"adapter": "detector.py:Detector", "classes": ["plaque"]}, FIXED)
    before = (snapshot(model), snapshot(pictures))
    out = tmp_path / "check.json"
    assert check(model, pictures, out) == (0, "")
    assert (snapshot(model), snapshot(pictures)) == before and not (model / "__pycache__").exists()
    blank = next(p for p in json.loads(out.read_text(encoding="utf-8"))["pictures"] if p["picture"] == "blank.png")
    assert blank == {"picture": "blank.png", "objects": [], "warnings": []}


@pytest.mark.parametrize("make", ["no card", "invalid card", "format 2", "missing weights", "missing network",
                                  "fails to load", "fails to run"])
def test_a_model_at_fault_exits_with_2_and_leaves_no_output(tmp_path, pictures, make):
    folder = tmp_path / "model"
    card = {"adapter": "detector.py:Detector", "classes": ["plaque"]}
    if make == "no card":
        folder.mkdir()
    elif make == "invalid card":
        write_model(folder, {"adapter": "detector.py", "classes": ["plaque"]}, FIXED)
    elif make == "format 2":
        write_model(folder, {**card, "format": 2}, FIXED)
    elif make == "missing weights":
        write_model(folder, {**card, "weights": "net.pt"}, FIXED)
    elif make == "missing network":
        write_model(folder, {"adapter": ADAPTER, "classes": ["spot"],
                             "onnx": {"file": "net.onnx", "decode": [{"class": "spot", "channel": 0, "decoding": "centre_map"}]}})
    elif make == "fails to load":
        write_model(folder, card, "class Detector:\n    def load(self, folder, device):\n        raise ValueError('bad')\n")
    else:
        write_model(folder, card, "class Detector:\n    def detect(self, image):\n        raise RuntimeError('broken')\n")
    out = tmp_path / "check.json"
    out.write_text("left by an earlier run", encoding="utf-8")
    code, reason = check(folder, pictures, out)
    assert code == 2 and reason and "\n" not in reason
    assert not out.exists()


@pytest.mark.parametrize("make", ["no pictures folder", "no PNG", "unreadable picture", "missing module", "out is a folder"])
def test_a_check_that_cannot_run_exits_with_1_and_leaves_no_output(tmp_path, pictures, make):
    model = write_model(tmp_path / "fixed", {"adapter": "detector.py:Detector", "classes": ["plaque"]}, FIXED)
    out = tmp_path / "check.json"
    out.write_text("left by an earlier run", encoding="utf-8")
    if make == "no pictures folder":
        pictures = tmp_path / "nowhere"
    elif make == "no PNG":
        for png in pictures.glob("*.png"):
            png.unlink()
    elif make == "unreadable picture":
        (pictures / "broken.png").write_bytes(b"\x89PNG\r\n\x1a\n this is not a picture")
    elif make == "missing module":
        (model / "detector.py").write_text("import a_module_that_is_not_installed\n" + FIXED, encoding="utf-8")
    else:
        out.unlink()
        out.mkdir()
    code, reason = check(model, pictures, out)
    assert code == 1 and reason and "\n" not in reason, reason
    assert not out.is_file()
    if make == "missing module":
        assert "a_module_that_is_not_installed" in reason


def test_wrong_arguments_exit_with_1(tmp_path):
    assert run(["only-a-folder"])[0] == 1
    assert run([str(tmp_path), "--pictures", str(tmp_path), "--out", str(tmp_path / "o.json"), "--device", "gpu"])[0] == 1


def test_the_command_is_inferra_model_check_and_says_its_reason_on_the_error_stream(tmp_path, pictures):
    out = tmp_path / "check.json"
    done = subprocess.run([sys.executable, "-m", "inferra", "model", "check", str(tmp_path / "nothing"), "--pictures",
                           str(pictures), "--out", str(out)], capture_output=True, text=True, timeout=120)
    assert done.returncode == 2 and done.stdout == "" and "model.json" in done.stderr.strip().splitlines()[-1]
    assert not out.exists()


def test_wrong_arguments_still_remove_an_output_file_from_an_earlier_run(tmp_path, pictures):
    out = tmp_path / "check.json"
    out.write_text("left by an earlier run", encoding="utf-8")
    assert check(tmp_path / "model", pictures, out, "--device", "gpu")[0] == 1
    assert not out.exists()
    out.write_text("left by an earlier run", encoding="utf-8")
    assert run([str(tmp_path / "model"), f"--out={out}"])[0] == 1
    assert not out.exists()


def test_no_compiled_copy_is_written_even_by_an_import_while_the_model_runs(tmp_path, pictures, monkeypatch):
    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    late = "class Detector:\n    def detect(self, image):\n        import helper_beside\n        return helper_beside.FOUND\n"
    model = write_model(tmp_path / "late", {"adapter": "detector.py:Detector", "classes": ["plaque"]}, late)
    (model / "helper_beside.py").write_text("FOUND = []\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(model))
    monkeypatch.delitem(sys.modules, "helper_beside", raising=False)
    assert check(model, pictures, tmp_path / "check.json") == (0, "")
    assert not (model / "__pycache__").exists() and sys.dont_write_bytecode is False
