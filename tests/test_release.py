"""What a release holds together: one version in the four places that state it, a contract whose worked example
the project command accepts, and public files that name no private tool and no internal record."""

import hashlib
import json
import re
import subprocess
import tomllib
from pathlib import Path

from PIL import Image

from conftest import write_model
from inferra import __version__
from inferra.project_command import run

ROOT = Path(__file__).parent.parent
CONTRACT = ROOT / "docs" / "export-contract.md"
PUBLIC = [CONTRACT, ROOT / "README.md", ROOT / "CHANGELOG.md", ROOT / ".claude-plugin" / "marketplace.json",
          *sorted(p for p in (ROOT / "plugins" / "inferra").rglob("*") if p.is_file() and "__pycache__" not in p.parts)]
RECORD = re.compile(r"\b(R|F|DEC|ISS|SPEC|P|T)-\d{3}(_[A-Z]+)?\b")
# The private exporter, its skills and its tools, held only as SHA-256 checksums of the lower-case words, so that
# this public repository never spells them
PRIVATE = frozenset({
    "035adff2ca08780af6aed2c1f631d1b27918e9000008d275b52124473380de6c",
    "1f034a1c67f3a9c9f4ba65c03b688d2ad8a923495d422bbeda29feeebe0ce0eb",
    "df7c9e3eb24e52383199d5ef118a187de567a57377d5f30d6e0fee7a2f4048f6",
    "34ad81824e01203d3082930655f5c9727f27c33ea2c748775a1b9ad75268319c",
    "0c52613d21623199d90660b4c0959443a3f9916af8535082c6bdbbfd6430414a",
    "295a4a91a6fa4da9a9922f82f5ac8077e7d3f98d43160a7027dcdf6fce50e485",
    "8881e0d339f4f3941fcc1ae3d4f254a66e2fe53c1df69aa4eb03e5ce8ccc43f9",
    "0713f136ea316c8f3e274d55012e3bf10d05b5263837187a39593ff0d8838dfa"})


def test_the_four_places_that_state_the_version_agree():
    package = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    plugin = json.loads((ROOT / "plugins" / "inferra" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    catalog = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert {package, __version__, plugin["version"], catalog["plugins"][0]["version"]} == {package}


def _words(text: str) -> set[str]:
    """Every word of the text in lower case, and each part of a word joined by hyphens or underscores."""
    words = set(re.findall(r"[a-z0-9][a-z0-9_-]*", text.lower()))
    return words | {part for word in words for part in re.split(r"[-_]", word) if part}


def _named(text: str, checksums: frozenset[str]) -> set[str]:
    """The words of the text whose checksums are listed."""
    return {word for word in _words(text) if hashlib.sha256(word.encode("utf-8")).hexdigest() in checksums}


def _tracked() -> list[Path]:
    """Every text file git tracks in the repository, or the public files when git cannot say."""
    try:
        listed = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return PUBLIC
    return [ROOT / line for line in listed.splitlines() if line and (ROOT / line).is_file()] or PUBLIC


def test_no_file_of_the_repository_names_an_internal_record_or_a_private_tool():
    for path in _tracked():
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:  # a picture or another binary file
            continue
        assert not RECORD.search(text), (path, RECORD.search(text))
        assert not _named(text, PRIVATE), path


def test_the_name_check_finds_a_listed_word_inside_a_joined_word():
    listed = frozenset({hashlib.sha256(b"zebra").hexdigest()})
    assert _named("a Zebra-crossing and a zebra_stripe", listed) == {"zebra"}
    assert not _named("zebras", listed)


def _worked_example() -> dict:
    """The manifest of the contract's worked example."""
    text = CONTRACT.read_text(encoding="utf-8")
    block = re.search(r"### A worked example.*?```json\n(.*?)\n```", text, re.S)
    return json.loads(block.group(1))


def test_the_project_command_accepts_a_hand_over_folder_built_from_the_contract_s_worked_example(tmp_path):
    manifest = _worked_example()
    handover = tmp_path / "artifacts" / "exports" / "inferra"
    (handover / "images").mkdir(parents=True)
    (handover / "ground-truth").mkdir()
    models = [m["id"] for m in manifest["models"]]
    for entry in manifest["pictures"]:
        picture = handover / entry["file"]
        Image.new("RGB", (entry["width"], entry["height"]), "gray").save(picture)
        with picture.open("ab") as grown:  # the listed size, made up in the example
            grown.write(b"\0" * (entry["size"] - picture.stat().st_size))
        case = {"source": entry["dataset"], "split": "test", "licence": "CC BY 4.0", "note": "",
                "seen": {m: "not seen" for m in models}, "used_as": {m: "test" for m in models}}
        (handover / entry["case_file"]).write_text(json.dumps(case), encoding="utf-8")
        marks = {"picture": entry["name"], "note": "", "distance": 10,
                 "marks": [{"x": 100.0, "y": 80.0, "cls": manifest["ground_truth"]["classes"][0]}]}
        stem = entry["name"].rsplit(".", 1)[0]
        (handover / "ground-truth" / f"{stem}.marks.json").write_text(json.dumps(marks), encoding="utf-8")
    for model in manifest["models"]:
        write_model((handover / model["folder"]).resolve(), {"adapter": "detector.py:Detector", "classes": ["plaque"]},
                    "class Detector: pass")
    (handover / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    code, answer = run([str(handover), "--data", str(tmp_path / "data")])
    assert code == 0, answer
    assert (answer["outcome"], answer["name"], answer["pictures"], answer["models"], answer["warnings"]) == (
        "created", "Plaque study: plates", 2, ["plaque-finder"], [])
