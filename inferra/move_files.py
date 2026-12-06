"""What the move of a format 1 project rests on: renaming without replacing, writing a file whole, adding a
picture's name to a marks file so that it can be taken out again exactly, and the failure a move reports."""

from __future__ import annotations

import errno
import json
from pathlib import Path

from inferra.move_plan import JOURNAL

PART = ".part"  # the suffix of a file Inferra is still writing


class MoveFailed(RuntimeError):
    """A move that failed. left_behind names each step that could not be undone; when it is empty, the folder
    is exactly as it was before the move."""

    def __init__(self, message: str, left_behind: tuple[str, ...] = ()) -> None:
        """Keep the plain message and the steps that could not be undone."""
        super().__init__(message)
        self.left_behind = tuple(left_behind)


def rename_new(source: Path, target: Path) -> None:
    """Rename source to target, refusing to replace a file that exists (POSIX would replace it silently)."""
    if Path(target).exists():
        raise FileExistsError(errno.EEXIST, "A file of that name exists already", str(target))
    Path(source).rename(target)


def write_whole(path: Path, data: bytes) -> None:
    """Write a file whole through a temporary file beside it, which never stays behind."""
    path = Path(path)
    temporary = path.with_name(path.name + PART)
    try:
        temporary.write_bytes(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _insertion(picture: str) -> str:
    """The text the move adds after a marks file's opening brace: the picture's name as the first field."""
    return '\n "picture": ' + json.dumps(picture, ensure_ascii=False) + ","


def _brace(text: str) -> int:
    """Where a marks file's opening brace is. Raises ValueError when the text does not start with one."""
    at = len(text) - len(text.lstrip())
    if text[at:at + 1] != "{":
        raise ValueError("the marks file does not hold a JSON object")
    return at


def with_picture(text: str, picture: str) -> str:
    """A marks file's text with its picture's name added as the first field and every other byte kept, so the
    field can be taken out again exactly."""
    at = _brace(text)
    return text[:at + 1] + _insertion(picture) + text[at + 1:]


def without_picture(text: str, picture: str) -> str | None:
    """A marks file's text with the field the move added taken out again, or None when it holds no such field."""
    at = _brace(text)
    added = _insertion(picture)
    return text[:at + 1] + text[at + 1 + len(added):] if text[at + 1:].startswith(added) else None


def drop_journal(folder: Path) -> None:
    """Remove the journal, which is Inferra's own record and not one of the person's files."""
    (Path(folder) / JOURNAL).unlink(missing_ok=True)


def why(error: BaseException) -> str:
    """The reason an error gives, as a plain phrase."""
    return (error.strerror if isinstance(error, OSError) and error.strerror else str(error)) or type(error).__name__
