"""The Claude Code plugin's helper (plugins/inferra/scripts/inferra_plugin.py): it reads three names of the settings
file and nothing else, writes it only as setup asks, finds the `inferra` command, and passes requests on to it.

Every test gives the helper a temporary home folder, so no test reads or writes the real settings file.
"""

import ast
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from handover_kit import make_handover
from inferra.project_list import new_project_folder
from test_open_command import free_port, serving

HELPER = Path(__file__).parent.parent / "plugins" / "inferra" / "scripts" / "inferra_plugin.py"
SCRIPTS = Path(sys.executable).parent  # this environment's commands, the `inferra` command among them
SECRET = "sk-not-a-real-key-7f3e"
_spec = importlib.util.spec_from_file_location("inferra_plugin", HELPER)
helper = importlib.util.module_from_spec(_spec)
_writes, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # no compiled copy in the plugin's folder
_spec.loader.exec_module(helper)
sys.dont_write_bytecode = _writes


def system_path() -> str:
    """A PATH with Windows' own folder only, where neither `inferra` nor uv is."""
    return os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32") if os.name == "nt" else "/usr/bin"


def environment(**more) -> dict:
    """An environment with this environment's `inferra` command on the path and none of the plugin's names."""
    environ = {k: v for k, v in os.environ.items() if k not in helper.KEYS}
    environ["PATH"] = str(SCRIPTS) + os.pathsep + environ.get("PATH", "")
    environ.update(more)
    return environ


def settings_file(home: Path, text: str) -> Path:
    """Write the settings file of home, byte for byte."""
    path = home / ".env_claude"
    path.write_bytes(text.encode("utf-8"))
    return path


def test_the_helper_uses_python_s_standard_library_only():
    tree = ast.parse(HELPER.read_text(encoding="utf-8"))
    imported = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    imported |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
    assert imported - {"__future__"} <= set(sys.stdlib_module_names)


def test_only_lines_with_exactly_the_three_names_are_read_and_the_last_one_counts():
    text = ("OTHER=1\nINFERRA_DIR_OLD=D:/no\n#INFERRA_DIR=D:/commented\nINFERRA_DIR=D:/first\n"
            "  export INFERRA_DIR =  \"D:/with spaces\"  \nINFERRA_EXPORTER_SKILL='some-plugin:export'\n"
            "INFERRA_DATA_DIR=\"D:/unmatched'\nEXPORT INFERRA_DIR=D:/no\n")
    assert helper.read_keys(text) == {"INFERRA_DIR": "D:/with spaces", "INFERRA_EXPORTER_SKILL": "some-plugin:export",
                                      "INFERRA_DATA_DIR": "\"D:/unmatched'"}


def test_the_root_comes_from_the_environment_then_the_settings_file_then_the_default(tmp_path):
    settings_file(tmp_path, "INFERRA_DIR=D:/from-the-file\nINFERRA_EXPORTER_SKILL=file:skill\n")
    found = helper.settings({"INFERRA_DIR": "E:/from-the-environment"}, tmp_path)
    assert (found["inferra_dir"], found["inferra_dir_from"]) == (str(Path("E:/from-the-environment")), "environment")
    found = helper.settings({}, tmp_path)
    assert (found["inferra_dir"], found["inferra_dir_from"], found["exporter_skill"]) == (
        str(Path("D:/from-the-file")), "settings file", "file:skill")
    (tmp_path / ".env_claude").unlink()
    found = helper.settings({}, tmp_path)
    assert (found["inferra_dir"], found["inferra_dir_from"], found["older_key"]) == (
        str(tmp_path / ".inferra"), "default", None)


def test_check_says_what_it_found_and_prints_nothing_else_from_the_file(tmp_path):
    settings_file(tmp_path, f"API_KEY={SECRET}\nINFERRA_DATA_DIR=C:/Users/someone/.inferra\n")
    code, answer = helper.run(["check"], environment(), tmp_path)
    assert code == 0 and SECRET not in json.dumps(answer)
    assert answer["older_key"] == "C:/Users/someone/.inferra" and answer["inferra_dir_from"] == "default"
    assert Path(answer["inferra_command"]).parent == SCRIPTS and answer["needs_setup"] is True
    settings_file(tmp_path, "INFERRA_DIR=D:/inferra\n")
    assert helper.run(["check"], environment(), tmp_path)[1]["needs_setup"] is False


def test_a_settings_file_that_cannot_be_read_is_named_without_quoting_it(tmp_path):
    (tmp_path / ".env_claude").write_bytes(f"API_KEY={SECRET}\n".encode() + b"\xff\xfe broken\n")
    code, answer = helper.run(["check"], environment(), tmp_path)
    assert (code, answer["outcome"]) == (1, "failed") and "UTF-8" in answer["reason"]
    assert SECRET not in json.dumps(answer)


def test_the_command_is_looked_for_on_the_path_then_in_uv_s_tool_folder(tmp_path):
    assert helper.find_inferra({"PATH": system_path()}) is None
    assert helper.check({"PATH": system_path()}, tmp_path)["needs_setup"] is True
    uv = shutil.which("uv")
    if uv is None or shutil.which("inferra", path=str(Path(uv).parent)):
        pytest.skip("needs uv in a folder without an inferra command")
    tools = tmp_path / "tool-commands"
    tools.mkdir()
    (tools / ("inferra.exe" if os.name == "nt" else "inferra")).write_bytes(b"")
    environ = {**os.environ, "PATH": str(Path(uv).parent) + os.pathsep + system_path(), "UV_TOOL_BIN_DIR": str(tools)}
    assert Path(helper.find_inferra(environ)).parent == tools


def test_rename_key_changes_only_the_name_and_keeps_one_backup(tmp_path):
    before = (f"API_KEY={SECRET}\r\n  export INFERRA_DATA_DIR = \"C:\\Users\\someone\\.inferra\"  \r\n"
              "INFERRA_DATA_DIR_NOTE=keep\r\nLAST=no line break")
    path = settings_file(tmp_path, before)
    (tmp_path / ".env_claude.inferra-backup").write_text("an earlier backup", encoding="utf-8")
    code, answer = helper.run(["rename-key"], environment(), tmp_path)
    assert code == 0 and answer == {"ok": True, "outcome": "renamed", "key": "INFERRA_DIR",
                                    "folder": str(Path("C:\\Users\\someone\\.inferra")),
                                    "backup": str(tmp_path / ".env_claude.inferra-backup")}
    assert path.read_bytes() == before.replace("export INFERRA_DATA_DIR =", "export INFERRA_DIR =").encode("utf-8")
    assert (tmp_path / ".env_claude.inferra-backup").read_bytes() == before.encode("utf-8")
    assert sorted(p.name for p in tmp_path.iterdir()) == [".env_claude", ".env_claude.inferra-backup"]


def test_rename_key_without_a_backup_leaves_no_copy_of_the_settings_file(tmp_path):
    path = settings_file(tmp_path, f"API_KEY={SECRET}\nINFERRA_DATA_DIR=C:/x\n")
    code, answer = helper.run(["rename-key", "--no-backup"], environment(), tmp_path)
    assert code == 0 and answer == {"ok": True, "outcome": "renamed", "key": "INFERRA_DIR",
                                    "folder": str(Path("C:/x")), "backup": None}
    assert path.read_text(encoding="utf-8") == f"API_KEY={SECRET}\nINFERRA_DIR=C:/x\n"
    assert [p.name for p in tmp_path.iterdir()] == [".env_claude"]


def test_rename_key_without_a_backup_leaves_an_earlier_copy_as_it_is(tmp_path):
    settings_file(tmp_path, "INFERRA_DATA_DIR=C:/x\n")
    earlier = tmp_path / ".env_claude.inferra-backup"
    earlier.write_text("an earlier backup", encoding="utf-8")
    assert helper.run(["rename-key", "--no-backup"], environment(), tmp_path)[1]["outcome"] == "renamed"
    assert earlier.read_text(encoding="utf-8") == "an earlier backup"


def test_a_write_without_a_backup_that_fails_leaves_the_file_as_it_was_and_nothing_beside_it(tmp_path, monkeypatch):
    path = settings_file(tmp_path, f"API_KEY={SECRET}\nINFERRA_DATA_DIR=C:/x\n")

    def refuse(source, target):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(helper.os, "replace", refuse)
    code, answer = helper.run(["rename-key", "--no-backup"], environment(), tmp_path)
    assert (code, answer["outcome"]) == (1, "failed") and str(path) in answer["reason"]
    assert [p.name for p in tmp_path.iterdir()] == [".env_claude"]
    assert path.read_text(encoding="utf-8") == f"API_KEY={SECRET}\nINFERRA_DATA_DIR=C:/x\n"


@pytest.mark.parametrize(("text", "code", "outcome"), [
    ("INFERRA_DATA_DIR=C:/a\nINFERRA_DATA_DIR=C:/b\n", 2, "refused"),
    ("INFERRA_DATA_DIR=C:/a\nINFERRA_DIR=C:/b\n", 0, "unchanged"),
    ("OTHER=1\n", 2, "refused")], ids=["two older lines", "the new line is there", "no older line"])
def test_rename_key_changes_nothing_when_it_cannot_tell_which_line(tmp_path, text, code, outcome):
    path = settings_file(tmp_path, text)
    exit_code, answer = helper.run(["rename-key"], environment(), tmp_path)
    assert (exit_code, answer["outcome"]) == (code, outcome)
    assert path.read_bytes() == text.encode("utf-8") and not (tmp_path / ".env_claude.inferra-backup").exists()


def test_set_root_makes_the_folder_and_adds_the_line_in_the_file_s_own_line_ending(tmp_path):
    before = f"API_KEY={SECRET}\r\nLAST=no line break"
    path = settings_file(tmp_path, before)
    root = tmp_path / "Inferra root"
    code, answer = helper.run(["set-root", str(root)], environment(), tmp_path)
    assert code == 0 and answer == {"ok": True, "outcome": "added", "key": "INFERRA_DIR", "folder": str(root),
                                    "backup": str(tmp_path / ".env_claude.inferra-backup")}
    assert path.read_bytes() == f'{before}\r\nINFERRA_DIR="{root}"\r\n'.encode("utf-8") and root.is_dir()
    assert helper.settings({}, tmp_path)["inferra_dir"] == str(root)
    assert helper.run(["set-root", str(tmp_path / "other")], environment(), tmp_path)[1]["outcome"] == "unchanged"
    assert not (tmp_path / "other").exists()


def test_set_root_without_a_settings_file_creates_it_with_one_line_and_no_backup(tmp_path):
    root = tmp_path / "inferra"
    code, answer = helper.run(["set-root", str(root)], environment(), tmp_path)
    assert (code, answer["backup"]) == (0, None)
    assert (tmp_path / ".env_claude").read_text(encoding="utf-8") == f"INFERRA_DIR={root}\n"
    assert helper.run(["set-root", "relative/folder"], {}, tmp_path / "elsewhere")[0] == 1


def test_update_and_open_pass_on_the_inferra_command_s_answer_with_the_folders_below_the_root(tmp_path):
    root = tmp_path / "root"
    environ = environment(INFERRA_DIR=str(root))
    handover = make_handover(tmp_path / "artifacts")
    code, answer = helper.run(["update", str(handover)], environ, tmp_path)
    assert (code, answer["outcome"]) == (0, "created")
    assert Path(answer["folder"]).parent == root / "data"
    assert helper.run(["update", str(handover)], environ, tmp_path)[1]["outcome"] == "unchanged"
    (handover / "manifest.json").write_text("{half", encoding="utf-8")
    code, answer = helper.run(["update", str(handover)], environ, tmp_path)
    assert (code, answer["ok"]) == (2, False) and answer["reason"]  # the project command's refusal, passed on
    new_project_folder(root / "data", "Colonies", "20261201b")
    (root / "models").mkdir()
    port = free_port()
    with serving(root / "data", root / "models", port):
        code, answer = helper.run(["open", "colonies", "--port", str(port), "--link-only"], environ, tmp_path)
        assert (code, answer["outcome"], answer["link"]) == (0, "ready", f"http://127.0.0.1:{port}/?project=20261201b")
        code, answer = helper.run(["open", "bees", "--port", str(port)], environ, tmp_path)
        assert (code, answer["outcome"]) == (2, "not_found")


def test_without_the_inferra_command_open_and_update_say_it_is_not_installed(tmp_path):
    code, answer = helper.run(["open", "Plaques"], {"PATH": system_path()}, tmp_path)
    assert (code, answer["outcome"]) == (2, "not_installed")


def test_the_helper_runs_through_uv_outside_any_project_and_prints_one_line(tmp_path):
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("needs uv")
    environ = {**environment(), "USERPROFILE": str(tmp_path), "HOME": str(tmp_path)}
    done = subprocess.run([uv, "run", "--no-project", str(HELPER), "check"], capture_output=True, env=environ,
                          cwd=tmp_path, timeout=300)
    lines = done.stdout.decode("utf-8").splitlines()
    assert done.returncode == 0 and len(lines) == 1, done.stderr.decode("utf-8", "replace")[-1000:]
    assert json.loads(lines[0])["inferra_dir"] == str(tmp_path / ".inferra")
    assert sorted(p.name for p in tmp_path.iterdir()) == []


def _attributes(path: Path) -> int:
    """The file's Windows attributes, or its permission bits elsewhere."""
    if os.name != "nt":
        return path.stat().st_mode & 0o777
    import ctypes

    return ctypes.windll.kernel32.GetFileAttributesW(str(path)) & 0x2  # hidden


def test_a_write_keeps_the_settings_file_s_permissions_and_hidden_mark(tmp_path):
    path = settings_file(tmp_path, f"API_KEY={SECRET}\nINFERRA_DATA_DIR=C:/x\n")
    if os.name == "nt":
        import ctypes

        assert ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x2 | 0x20)  # hidden, archive
    else:
        path.chmod(0o600)
    before = _attributes(path)
    assert helper.run(["rename-key"], environment(), tmp_path)[1]["outcome"] == "renamed"
    assert _attributes(path) == before and before


def test_a_write_that_fails_leaves_no_copy_of_the_file_and_names_it(tmp_path, monkeypatch):
    path = settings_file(tmp_path, f"API_KEY={SECRET}\nINFERRA_DATA_DIR=C:/x\n")

    def refuse(source, target):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(helper.os, "replace", refuse)
    code, answer = helper.run(["rename-key"], environment(), tmp_path)
    assert (code, answer["outcome"]) == (1, "failed") and str(path) in answer["reason"]
    assert SECRET not in json.dumps(answer)
    assert sorted(p.name for p in tmp_path.iterdir()) == [".env_claude", ".env_claude.inferra-backup"]
    assert path.read_text(encoding="utf-8") == f"API_KEY={SECRET}\nINFERRA_DATA_DIR=C:/x\n"


def test_a_byte_order_mark_does_not_hide_the_first_line(tmp_path):
    path = settings_file(tmp_path, "\ufeffINFERRA_DATA_DIR=C:/x\nOTHER=1\n")
    assert helper.run(["rename-key"], environment(), tmp_path)[1]["outcome"] == "renamed"
    assert path.read_text(encoding="utf-8") == "\ufeffINFERRA_DIR=C:/x\nOTHER=1\n"
    settings_file(tmp_path, "\ufeffINFERRA_DIR=C:/x\nINFERRA_DATA_DIR=C:/y\n")
    assert helper.run(["rename-key"], environment(), tmp_path)[1]["outcome"] == "unchanged"
