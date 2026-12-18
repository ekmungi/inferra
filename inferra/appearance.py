"""Light, dark or as the computer: the reader's one choice, and the files of the shared look the page wears.

The choice lies in a file that every app with the shared look reads (inferra.look.shared_look). Inferra also keeps it in
its data folder: that copy holds when the shared file has no choice, and when a choice could not be written there.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from inferra.look import shared_look
from inferra.safe_write import write_text_safely

log = logging.getLogger(__name__)

LOOK_DIR = Path(shared_look.__file__).resolve().parent
PAGE_FILES = (".css", ".js", ".woff2")  # what the page may ask for; the server's own code is not served
START_MODE = "auto"


class ModeRequest(BaseModel):
    """The mode the reader chose."""

    mode: Literal["auto", "light", "dark"]


class Appearance:
    """The choice of light, dark or as the computer, read and kept for one data folder."""

    def __init__(self, data_dir: Path) -> None:
        self._file = Path(data_dir) / "appearance.json"

    def _own(self) -> dict:
        """What Inferra itself kept: {"mode", "shared"}; a missing or damaged file is no choice."""
        try:
            kept = json.loads(self._file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return kept if isinstance(kept, dict) and kept.get("mode") in shared_look.MODES else {}

    def mode(self) -> str:
        """The mode that holds now: the shared one, unless the last choice could not be written there."""
        own = self._own()
        if own and not own.get("shared", True):
            return own["mode"]
        return shared_look.read_mode() or own.get("mode", START_MODE)

    def choose(self, mode: str) -> bool:
        """Keep a choice for every app; False when it holds in Inferra only, because the shared file refused it."""
        try:
            shared_look.save_mode(mode)
            shared = True
        except OSError:
            log.exception("the choice of light or dark could not be shared with the other apps")
            shared = False
        write_text_safely(self._file, json.dumps({"mode": mode, "shared": shared}))
        return shared


def look_routes(appearance: Appearance) -> APIRouter:
    """The requests for the choice and for the files of the shared look."""
    router = APIRouter()

    @router.get("/api/look")
    def mode() -> dict:
        """The mode the page wears."""
        return {"mode": appearance.mode()}

    @router.post("/api/look")
    def choose(request: ModeRequest) -> dict:
        """Keep the reader's choice; shared says whether it counts in the other apps too."""
        return {"mode": request.mode, "shared": appearance.choose(request.mode)}

    @router.get("/look/{name:path}")
    def look_file(name: str) -> FileResponse:
        """One file of the shared look for the page."""
        path = (LOOK_DIR / name).resolve()
        if not path.is_relative_to(LOOK_DIR) or path.suffix not in PAGE_FILES or not path.is_file():
            raise HTTPException(404, "There is no such file.")
        return FileResponse(path)

    return router
