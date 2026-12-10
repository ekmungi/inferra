"""The page's badge module and the server read the same case file wordings, defined once on each side."""

import json
import re
from pathlib import Path

from inferra.library import SEEN, USED_AS

BADGE = Path(__file__).parent.parent / "inferra" / "static" / "badge.js"


def _array(name: str) -> list:
    """The JSON array the badge module assigns to the constant called name."""
    found = re.search(rf"const {name} = (\[[^\]]*\]);", BADGE.read_text(encoding="utf-8"))
    assert found, f"badge.js has no const {name} = [...]"
    return json.loads(found.group(1))


def test_the_badge_reads_the_seen_wordings_the_server_keeps():
    """badge.js's SEEN equals the server's, in the same order."""
    assert _array("SEEN") == list(SEEN)


def test_the_badge_reads_the_used_as_wordings_the_server_keeps():
    """badge.js's USED_AS equals the server's, in the same order."""
    assert _array("USED_AS") == list(USED_AS)
