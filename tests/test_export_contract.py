"""The published export contract names every setting and key Inferra reads from a model card, so other programs
that build against it are never missing one."""

from pathlib import Path

from inferra.onnx.settings import DECODER_SETTINGS, SETTINGS
from inferra.plugins import MODEL_FORMAT

CONTRACT = Path(__file__).resolve().parents[1] / "docs" / "export-contract.md"
CARD_KEYS = ("format", "adapter", "name", "description", "classes", "target_classes", "colors",
             "count_label", "mpp", "options", "weights", "onnx")


def test_the_contract_lists_every_onnx_setting():
    text = CONTRACT.read_text(encoding="utf-8")
    names = set(SETTINGS) | {n for keys in DECODER_SETTINGS.values() for n in keys}
    assert [n for n in sorted(names) if f"`{n}`" not in text] == []


def test_the_contract_lists_every_model_card_key_and_its_format():
    text = CONTRACT.read_text(encoding="utf-8")
    assert [k for k in CARD_KEYS if f"`{k}`" not in text] == []
    assert f"`model.json` format {MODEL_FORMAT}" in text
