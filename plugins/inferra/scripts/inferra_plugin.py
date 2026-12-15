"""The helper of Inferra's Claude Code plugin: it reads and, on the person's yes, writes Inferra's settings key, finds
the `inferra` command, and passes the plugin's requests on to that command.

The skills run it as `uv run --no-project "${CLAUDE_PLUGIN_ROOT}/scripts/inferra_plugin.py" <command>`, so it uses
Python's standard library only and never touches the environment of the project the session works in. Every command
prints one line of JSON and exits with 0 for success, 2 for an answer the caller can act on, and 1 for a failure.

    check                    what the settings say, and where the `inferra` command is
    rename-key [--no-backup] rename the older INFERRA_DATA_DIR line of ~/.env_claude to INFERRA_DIR; the file as it
                             was is kept as ~/.env_claude.inferra-backup, unless --no-backup is given
    set-root <folder>        make the folder and add INFERRA_DIR=<folder> to ~/.env_claude
    open <what> [--port <port>] [--link-only]
                             `inferra open <what>` with the data and models folders below INFERRA_DIR
    update <hand-over folder>
                             `inferra project <folder>` with the data folder below INFERRA_DIR

Only this helper opens ~/.env_claude, which also holds other programs' secrets: it reads three names and nothing
else, and never prints or quotes any other line.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_KEY = "INFERRA_DIR"  # Inferra's root folder: projects in <root>/data and models in <root>/models
OLD_KEY = "INFERRA_DATA_DIR"  # the older name of the same line, renamed by setup
EXPORTER_KEY = "INFERRA_EXPORTER_SKILL"  # the skill that writes a research project's hand-over folder
KEYS = (ROOT_KEY, OLD_KEY, EXPORTER_KEY)
SETTINGS_NAME = ".env_claude"
BACKUP_NAME = ".env_claude.inferra-backup"
SUCCESS, FAILURE, REFUSED = 0, 1, 2


class Stop(Exception):
    """The command stops with an exit code and an answer."""

    def __init__(self, code: int, outcome: str, reason: str):
        super().__init__(reason)
        self.code = code
        self.answer = {"ok": False, "outcome": outcome, "reason": reason}


def line_name(line: str) -> str | None:
    """The name a settings line sets: the text before its first "=", without spaces or an "export " in front."""
    if "=" not in line:
        return None
    words = line.split("=", 1)[0].lstrip("\ufeff").split()
    if len(words) == 2 and words[0] == "export":
        return words[1]
    return words[0] if len(words) == 1 else None


def line_value(line: str) -> str:
    """The value a settings line sets: the text after its first "=", without spaces or one pair of quotes around it."""
    value = line.split("=", 1)[1].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return value


def settings_path(home: Path) -> Path:
    """The settings file of the person's home folder."""
    return Path(home) / SETTINGS_NAME


def read_text(path: Path) -> str:
    """The settings file's text, "" when there is none. Raises Stop, without quoting the file."""
    try:
        return path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return ""
    except UnicodeDecodeError:
        raise Stop(FAILURE, "failed", f"the settings file {path} is not UTF-8 text") from None
    except OSError as error:
        raise Stop(FAILURE, "failed", f"the settings file {path} cannot be read: {error.strerror}") from None


def read_keys(text: str) -> dict[str, str]:
    """The values of the plugin's three names in the text; the last line of a name counts."""
    found = {}
    for line in text.lstrip("﻿").splitlines():
        name = line_name(line)
        if name in KEYS:
            found[name] = line_value(line)
    return found


def settings(environ: dict, home: Path) -> dict:
    """What the settings say: Inferra's root folder and where it came from, the older line's value and the exporter's
    skill. The environment comes first, then the settings file, then the default ~/.inferra."""
    found = read_keys(read_text(settings_path(home)))
    if environ.get(ROOT_KEY, "").strip():
        root, source = environ[ROOT_KEY].strip(), "environment"
    elif found.get(ROOT_KEY):
        root, source = found[ROOT_KEY], "settings file"
    else:
        root, source = str(Path(home) / ".inferra"), "default"
    exporter = environ.get(EXPORTER_KEY, "").strip() or found.get(EXPORTER_KEY) or None
    return {"inferra_dir": str(Path(os.path.expanduser(root))), "inferra_dir_from": source,
            "older_key": found.get(OLD_KEY) or None, "exporter_skill": exporter}


def find_inferra(environ: dict) -> str | None:
    """The `inferra` command: on the path, else in uv's folder of tool commands; None when neither has it. It is
    found, never run."""
    on_path = shutil.which("inferra", path=environ.get("PATH"))
    if on_path:
        return on_path
    uv = shutil.which("uv", path=environ.get("PATH"))
    if not uv:
        return None
    try:
        done = subprocess.run([uv, "tool", "dir", "--bin"], capture_output=True, text=True, timeout=60, env=environ)
    except (OSError, subprocess.SubprocessError):
        return None
    folder = Path(done.stdout.strip()) if done.returncode == 0 and done.stdout.strip() else None
    if folder is None:
        return None
    for name in ("inferra.exe", "inferra"):
        if (folder / name).is_file():
            return str(folder / name)
    return None


def check(environ: dict, home: Path) -> dict:
    """The answer of `check`: the settings, the command, and whether setup should run first."""
    found = settings(environ, home)
    command = find_inferra(environ)
    return {"ok": True, "outcome": "checked", **found, "inferra_command": command,
            "needs_setup": found["inferra_dir_from"] == "default" or command is None}


def line_ending(text: str) -> str:
    """The file's own line ending: Windows' when its first line break is one, otherwise a plain line feed."""
    first = text.find("\n")
    return "\r\n" if first > 0 and text[first - 1] == "\r" else "\n"


def _windows_marks(path: Path) -> int | None:
    """The file's hidden, system and read-only marks on Windows; None elsewhere or when they cannot be read."""
    if os.name != "nt":
        return None
    import ctypes

    marks = ctypes.windll.kernel32.GetFileAttributesW(str(path))
    return None if marks == -1 or marks == 0xFFFFFFFF else marks & (0x1 | 0x2 | 0x4)


def replace_file(path: Path, text: str, backup: bool) -> Path | None:
    """Write the text to path under a temporary name and rename it into place, after copying the old file to the one
    backup beside it when backup is true. The new file keeps the old one's permissions and, on Windows, its hidden
    mark. The backup's path, or None. Raises Stop, leaving no temporary copy behind."""
    copy = path.with_name(BACKUP_NAME) if backup else None
    temporary = path.with_name(f"{SETTINGS_NAME}.inferra-writing")
    existed = path.exists()
    mode = path.stat().st_mode & 0o777 if existed else 0o600
    marks = _windows_marks(path) if existed else None
    try:
        if copy is not None:
            shutil.copy2(path, copy)
        handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), mode)
        with os.fdopen(handle, "wb") as written:
            written.write(text.encode("utf-8"))
        if os.name != "nt":
            os.chmod(temporary, mode)
        os.replace(temporary, path)
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise Stop(FAILURE, "failed", f"the settings file {path} cannot be written: {error.strerror or error}") from None
    if marks:
        import ctypes

        ctypes.windll.kernel32.SetFileAttributesW(str(path), marks | 0x20)  # with the archive mark Windows sets
    return copy


def rename_key(home: Path, backup: bool = True) -> tuple[int, dict]:
    """Rename the one INFERRA_DATA_DIR line to INFERRA_DIR, keeping every other byte. The answer names the copy made
    of the file as it was, or has no backup when backup is false; a copy from an earlier run is not touched."""
    path = settings_path(home)
    text = read_text(path)
    lines = text.splitlines(keepends=True)
    if any(line_name(line) == ROOT_KEY for line in lines):
        return SUCCESS, {"ok": True, "outcome": "unchanged", "key": ROOT_KEY,
                         "reason": f"the settings file already has {ROOT_KEY}; nothing was changed"}
    older = [index for index, line in enumerate(lines) if line_name(line) == OLD_KEY]
    if not older:
        raise Stop(REFUSED, "refused", f"the settings file {path} has no {OLD_KEY} line to rename")
    if len(older) > 1:
        raise Stop(REFUSED, "refused", f"the settings file {path} has {len(older)} {OLD_KEY} lines, so nothing was "
                   f"changed; keep one of them and ask again")
    line = lines[older[0]]
    equals = line.index("=")
    lines[older[0]] = line[:equals].replace(OLD_KEY, ROOT_KEY, 1) + line[equals:]
    copy = replace_file(path, "".join(lines), backup=backup)
    folder = str(Path(os.path.expanduser(line_value(line))))
    return SUCCESS, {"ok": True, "outcome": "renamed", "key": ROOT_KEY, "folder": folder,
                     "backup": str(copy) if copy else None}


def set_root(home: Path, folder: str) -> tuple[int, dict]:
    """Make the folder and add INFERRA_DIR=<folder> at the end of the settings file, or create the file with it."""
    path = settings_path(home)
    text = read_text(path)
    if ROOT_KEY in read_keys(text):
        return SUCCESS, {"ok": True, "outcome": "unchanged", "key": ROOT_KEY,
                         "reason": f"the settings file already has {ROOT_KEY}; nothing was changed"}
    root = Path(os.path.expanduser(folder.strip()))
    if not folder.strip() or not root.is_absolute():
        raise Stop(FAILURE, "failed", "give the root folder as a full path")
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise Stop(FAILURE, "failed", f"the folder {root} cannot be made: {error.strerror}") from None
    value = f'"{root}"' if any(c.isspace() or c in "#'\"" for c in str(root)) else str(root)
    if not path.exists():
        replace_file(path, f"{ROOT_KEY}={value}\n", backup=False)
        return SUCCESS, {"ok": True, "outcome": "added", "key": ROOT_KEY, "folder": str(root), "backup": None}
    ending = line_ending(text)
    start = text if not text or text.endswith("\n") else text + ending
    copy = replace_file(path, f"{start}{ROOT_KEY}={value}{ending}", backup=True)
    return SUCCESS, {"ok": True, "outcome": "added", "key": ROOT_KEY, "folder": str(root), "backup": str(copy)}


def pass_on(command: list[str], environ: dict) -> tuple[int, dict]:
    """Run an `inferra` command and pass on its one-line answer and exit code."""
    try:
        done = subprocess.run(command, capture_output=True, timeout=900, env=environ)
    except (OSError, subprocess.SubprocessError) as error:
        raise Stop(FAILURE, "failed", f"the inferra command could not run: {error}") from None
    lines = [line for line in done.stdout.decode("utf-8", "replace").splitlines() if line.strip()]
    try:
        answer = json.loads(lines[-1])
    except (IndexError, ValueError):
        said = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Stop(FAILURE, "failed", "the inferra command gave no answer"
                   + (f": {said[-1]}" if said else "")) from None
    return done.returncode, answer


def _inferra(environ: dict) -> str:
    """The `inferra` command, or Stop when it is not installed."""
    command = find_inferra(environ)
    if command is None:
        raise Stop(REFUSED, "not_installed", "the inferra command is not installed; set up the Inferra plugin")
    return command


def _parser() -> argparse.ArgumentParser:
    """The helper's commands and their arguments."""
    parser = argparse.ArgumentParser(prog="inferra_plugin.py", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    renaming = commands.add_parser("rename-key")
    renaming.add_argument("--no-backup", action="store_true")
    root = commands.add_parser("set-root")
    root.add_argument("folder")
    opening = commands.add_parser("open")
    opening.add_argument("what")
    opening.add_argument("--port")
    opening.add_argument("--link-only", action="store_true")
    update = commands.add_parser("update")
    update.add_argument("folder")
    return parser


def run(argv: list[str], environ: dict | None = None, home: Path | None = None) -> tuple[int, dict]:
    """Run one command and return its exit code and answer."""
    environ = dict(os.environ if environ is None else environ)
    home = Path.home() if home is None else Path(home)
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:  # argparse printed the usage, or the help, on its own
        if not stop.code:
            return SUCCESS, {"ok": True, "outcome": "help"}
        return FAILURE, {"ok": False, "outcome": "failed", "reason": "wrong arguments; the usage is on the error stream"}
    try:
        if args.command == "check":
            return SUCCESS, check(environ, home)
        if args.command == "rename-key":
            return rename_key(home, backup=not args.no_backup)
        if args.command == "set-root":
            return set_root(home, args.folder)
        root = Path(settings(environ, home)["inferra_dir"])
        if args.command == "update":
            return pass_on([_inferra(environ), "project", args.folder, "--data", str(root / "data")], environ)
        more = (["--port", args.port] if args.port else []) + (["--link-only"] if args.link_only else [])
        return pass_on([_inferra(environ), "open", args.what, "--data", str(root / "data"), "--models",
                        str(root / "models"), *more], environ)
    except Stop as stop:
        return stop.code, stop.answer
    except OSError as error:
        return FAILURE, {"ok": False, "outcome": "failed", "reason": f"{error.strerror or error}"}


def main() -> int:
    """Run the command line's command and print its answer as one line of UTF-8 JSON."""
    code, answer = run(sys.argv[1:])
    sys.stdout.buffer.write((json.dumps(answer, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.flush()
    return code


if __name__ == "__main__":
    sys.exit(main())
