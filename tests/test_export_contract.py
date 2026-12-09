"""The published export contract names every setting and key Inferra reads from a model card, so other programs
that build against it are never missing one. The keys are taken from the code that reads them, and they are looked
for only in the document's section on model.json, where the table that describes them is."""

import re
from pathlib import Path

from inferra.onnx.settings import DECODER_SETTINGS, SETTINGS
from inferra.plugins import MODEL_FORMAT

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "docs" / "export-contract.md"
CARD_READERS = (ROOT / "inferra" / "plugins.py", ROOT / "inferra" / "onnx" / "settings.py")
# card.get("key"...), card["key"] and "key" in card: every way the code reads a top-level key of a model card
CARD_KEY = re.compile(r'card(?:\.get\(|\[)"(\w+)"|"(\w+)" in card')
CARD_SECTION = re.compile(r"^## 5\. .*?(?=^## 6\. )", re.DOTALL | re.MULTILINE)


def _card_section() -> str:
    """The document's section on model.json."""
    found = CARD_SECTION.search(CONTRACT.read_text(encoding="utf-8"))
    assert found, "the contract has no section 5 on model.json followed by a section 6"
    return found.group(0)


def _card_keys() -> set[str]:
    """Every top-level model card key the code reads."""
    return {a or b for path in CARD_READERS for a, b in CARD_KEY.findall(path.read_text(encoding="utf-8"))}


def test_the_code_reads_the_card_keys_this_test_expects():
    # A guard on the guard: if the pattern stopped matching, the next tests would check nothing
    assert {"format", "adapter", "classes", "target_classes", "projects", "use_cases", "onnx"} <= _card_keys()


def test_the_contract_lists_every_model_card_key_and_its_format():
    section = _card_section()
    assert [k for k in sorted(_card_keys()) if f"`{k}`" not in section] == []
    assert f"`model.json` format {MODEL_FORMAT}" in section


def test_the_contract_lists_every_onnx_setting():
    section = _card_section()
    names = set(SETTINGS) | {n for keys in DECODER_SETTINGS.values() for n in keys}
    assert [n for n in sorted(names) if f"`{n}`" not in section] == []
