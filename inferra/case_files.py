"""Where a media file's case file sits: "<stem>.case.json" beside it, saying which models saw the file in training.

Kept apart from inferra.library, which loads the server's libraries, so that the project command can find case
files without loading them.
"""

from __future__ import annotations

from pathlib import Path

CASE_SUFFIX = ".case.json"


def sidecar(path: Path, suffix: str) -> Path:
    """The file beside a media file that holds its case: clip.mp4 -> clip.case.json."""
    return path.with_name(path.stem + suffix)
