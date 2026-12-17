"""`inferra open <what> [--answers <model id> | --model <model id>] [--data <folder>] [--models <folder>] [--port <port>]
[--link-only]`: show one project in Inferra, or the stored answers of one run in it (inferra.open_answers), or the project
with one model ready to run (inferra.open_model), starting Inferra when it is not running, and answer with one line of
JSON (docs/export-contract.md, section 8). It is how another program, such as a dashboard or the Claude Code plugin, opens a project.

The steps: hold a lock named after the port, so two requests at once start one copy; ask the port who answers;
find the project (inferra.open_find), bringing a hand-over folder's project up to date with the project command's
own code; start Inferra in a window of its own when nothing answers; wait until the running copy lists the project;
and open http://127.0.0.1:<port>/?project=<id>, with &answers=<model id> for one run or
&model=<model id> for one model, in a new browser tab. It never stops a process.
"""

from __future__ import annotations

import http.client
import json
import logging
import os
import shlex
import socket
import subprocess
import sys
import tempfile
import time
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from inferra.__main__ import DEFAULT_PORT, HOME
from inferra.command_line import FAILURE, REFUSED, SUCCESS, Arguments, WrongArguments, print_json
from inferra.file_lock import LockTimeout, held_file
from inferra.open_answers import asked_id, held_by, stop_for_old, stop_for_old_model, stop_for_unknown
from inferra.open_find import Stopped, find, listed
from inferra.open_model import SINCE as MODEL_SINCE, model_to_open
from inferra.project_list import folder_key

log = logging.getLogger(__name__)

CONNECT_SECONDS = 5.0  # Windows reports a refused connection to this computer only after about 2 seconds
ANSWER_SECONDS = 2.0  # for the whole answer once the connection is made
BUSY_SECONDS = 10.0  # how long a port that takes the connection but does not answer is asked again
START_SECONDS = 60.0  # how long a started Inferra may take to answer
LIST_SECONDS = 15.0  # how long the running copy may take to list the project, in all
ANSWER_BYTES = 4_000_000  # the most an answer may hold
LOCK_SECONDS = 120.0  # how long a second command for the same port waits for the first
POLL_SECONDS = 0.25
SW_SHOWMINNOACTIVE = 7  # Windows: show the new window minimised, without taking the focus from the browser
CAN_START = os.name == "nt"  # the command starts Inferra in a window of its own on Windows only


@dataclass(frozen=True)
class Running:
    """Who answers on the port: state "none" (the connection is refused), "inferra" (0.5 or later, with its version,
    data folder and process), "old" (an Inferra before 0.5, with its version), "silent" or "other"."""

    state: str
    version: str = ""
    data: str = ""
    pid: int | None = None


def _get(port: int, path: str, answer_seconds: float) -> tuple[int, bytes]:
    """GET path from 127.0.0.1:port directly, never through a proxy: the status and the body. The whole answer
    must arrive within answer_seconds of the connection, however the program sends it; TimeoutError otherwise."""
    with socket.create_connection(("127.0.0.1", port), timeout=CONNECT_SECONDS) as connection:
        deadline = time.monotonic() + answer_seconds
        request = f"GET {path} HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nAccept: application/json\r\n\r\n"
        connection.settimeout(answer_seconds)
        connection.sendall(request.encode("ascii"))
        received = bytearray()
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError(f"no whole answer within {answer_seconds} seconds")
            connection.settimeout(left)
            piece = connection.recv(65536)
            if not piece:
                break
            received += piece
            if len(received) > ANSWER_BYTES:
                raise http.client.HTTPException("the answer is too long")
    head, gap, body = bytes(received).partition(b"\r\n\r\n")
    words = head.split(b"\r\n", 1)[0].split()
    if not gap or len(words) < 2 or not words[0].startswith(b"HTTP/") or not words[1].isdigit():
        raise http.client.HTTPException("not an HTTP answer")
    return int(words[1]), body


def probe(port: int) -> Running:
    """Ask the port's /api/version once and say who answers."""
    try:
        status, body = _get(port, "/api/version", ANSWER_SECONDS)
    except ConnectionRefusedError:
        return Running("none")
    except TimeoutError:  # socket.timeout: no connection within CONNECT_SECONDS, or no answer within ANSWER_SECONDS
        return Running("silent")
    except (OSError, http.client.HTTPException):
        return Running("other")
    try:
        found = json.loads(body.decode("utf-8")) if status == 200 else None
    except ValueError:
        found = None
    if not isinstance(found, dict) or not isinstance(found.get("version"), str):
        return Running("other")
    if "data" not in found:
        return Running("old", found["version"])
    if not isinstance(found["data"], str) or not found["data"]:
        return Running("other")
    pid = found.get("pid")
    return Running("inferra", found["version"], found["data"], pid if isinstance(pid, int) else None)


def check_port(port: int) -> Running:
    """Who answers on the port, asked again for up to BUSY_SECONDS while something takes the connection silently."""
    deadline = time.monotonic() + BUSY_SECONDS
    while True:
        found = probe(port)
        if found.state != "silent" or time.monotonic() >= deadline:
            return found
        time.sleep(POLL_SECONDS)


def start_command(data: Path, models: Path, port: int) -> list[str]:
    """The command line that starts Inferra with this command's own Python, isolated from the folder it starts in."""
    return [sys.executable, "-I", "-m", "inferra", "--data", str(data), "--models", str(models), "--port", str(port),
            "--no-browser", "--pause-on-error"]


def start(command: list[str]) -> subprocess.Popen:
    """Start Inferra in a console window of its own, minimised, outside the caller's job where Windows allows it, so
    it keeps running after this command and its caller end."""
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = SW_SHOWMINNOACTIVE
    flags = subprocess.CREATE_NEW_CONSOLE
    try:
        return subprocess.Popen(command, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, startupinfo=info,
                                cwd=Path.home(), close_fds=True)
    except OSError as error:  # the caller's job does not let a process leave it
        log.info("starting Inferra inside the caller's job, because Windows refused to start it outside: %s", error)
        return subprocess.Popen(command, creationflags=flags, startupinfo=info, cwd=Path.home(), close_fds=True)


def wait_started(process: subprocess.Popen, port: int) -> Running | None:
    """The started Inferra once it answers on the port; None when it does not within START_SECONDS, or ended."""
    deadline = time.monotonic() + START_SECONDS
    while time.monotonic() < deadline:
        found = probe(port)
        if found.state == "inferra":
            return found
        if process.poll() is not None:
            return None
        time.sleep(POLL_SECONDS)
    return None


def _is_listed(project: object, project_id: str, answers: str | None) -> bool:
    """Whether an entry of the project list is the project, with the stored answers of one run when they are asked."""
    if not isinstance(project, dict) or project.get("id") != project_id:
        return False
    return answers is None or any(isinstance(held, dict) and held.get("model") == answers
                                  for held in project.get("answers") or [])


def wait_listed(port: int, project_id: str, answers: str | None = None) -> bool:
    """Whether the running copy lists the project, with the stored answers of the asked run when one is given, from
    a fresh scan, within LIST_SECONDS in all."""
    deadline = time.monotonic() + LIST_SECONDS
    while True:
        try:
            status, body = _get(port, "/api/projects?fresh=1", max(deadline - time.monotonic(), 0.01))
            projects = json.loads(body.decode("utf-8")) if status == 200 else []
            if any(_is_listed(p, project_id, answers) for p in projects):
                return True
        except (OSError, http.client.HTTPException, ValueError, TypeError) as error:
            log.info("the project list did not answer: %s", error)
        if time.monotonic() >= deadline:
            return False
        time.sleep(POLL_SECONDS)


def _port(text: str) -> int:
    """A port number from 1 to 65535, for the parser."""
    port = int(text)
    if not 1 <= port <= 65535:
        raise ValueError(text)
    return port


def _parser() -> Arguments:
    """The command's arguments: what to open, Inferra's folders and port, and whether to open the link."""
    parser = Arguments(prog="inferra open", description="Show one project in Inferra, starting Inferra when needed.")
    parser.add_argument("what", help="a hand-over folder, a folder that holds hand-over folders, a project's folder, "
                                     "or a project's id or name")
    one = parser.add_mutually_exclusive_group()
    one.add_argument("--answers", type=asked_id, default=None, metavar="MODEL_ID",
                     help="show the stored answers of this run beside the human annotations")
    one.add_argument("--model", type=asked_id, default=None, metavar="MODEL_ID",
                     help="open with this model chosen, ready for a picture of your own")
    parser.add_argument("--data", type=Path, default=None,
                        help="Inferra's folder of projects (default: the running Inferra's, or ~/.inferra/data)")
    parser.add_argument("--models", type=Path, default=HOME / "models", help="folder of model folders, for a start")
    parser.add_argument("--port", type=_port, default=None, help="Inferra's port (default: INFERRA_PORT, or 8800)")
    parser.add_argument("--link-only", action="store_true", help="answer with the link and open nothing")
    return parser


def _resolved(folder: Path) -> Path:
    """A folder's full path, resolved where the disk allows it."""
    try:
        return Path(folder).resolve()
    except (OSError, ValueError):
        return Path(os.path.abspath(folder))


def _projects(data: Path) -> list:
    """The projects listed for a data folder; none when the folder does not exist yet."""
    return listed(data) if data.is_dir() else []


def _stop_for(running: Running, port: int) -> None:
    """Raise Stopped when something other than Inferra 0.5 or later holds the port; return when it is free or one."""
    if running.state == "silent":
        raise Stopped("port_busy", f"Something on port {port} takes the connection but does not answer. Wait a moment "
                      "and ask again, or close the program that holds the port.", port=port)
    if running.state == "old":
        raise Stopped("old_inferra", f"An older Inferra, version {running.version}, runs on port {port}. Close its "
                      "window and ask again.", version=running.version, port=port)
    if running.state == "other":
        raise Stopped("port_taken", f"Another program than Inferra answers on port {port}. Close it, or give "
                      "Inferra another port.", port=port)


def _restart(data: Path, running_data: Path) -> Stopped:
    """The answer when the project belongs to another data folder than the running copy's."""
    return Stopped("needs_restart", f"The running Inferra uses the data folder {running_data}, and this project "
                   f"belongs to {data}. Close the running Inferra's window, which stops any run in progress, and ask "
                   "again.", data=str(data), running_data=str(running_data))


def _in_other_folder(what: str, data: Path, running_data: Path) -> tuple[str, object]:
    """For a running copy on another data folder than --data: the project of its own list, or Stopped."""
    try:
        kind, found = find(what, _projects(running_data), running_data)
    except Stopped as there:
        if there.outcome != "not_found":
            raise
        try:
            find(what, _projects(data), data)
        except Stopped as here:
            if here.outcome == "needs_choice":  # only the --data folder lists it, though more than once
                raise _restart(data, running_data) from None
            if here.outcome != "not_found":
                raise
            raise Stopped("not_found", f'Nothing matches "{what}" in {running_data}, which the running Inferra uses, '
                          f"or in {data}.", data=str(data), running_data=str(running_data),
                          names=there.fields.get("names", []) + here.fields.get("names", [])) from None
        raise _restart(data, running_data) from None
    if kind == "handover":
        raise _restart(data, running_data)
    return kind, found


def _open(args, port: int, opener: Callable[[str], object]) -> dict:
    """Show the project as the contract says, and return the answer; raises Stopped for any other outcome."""
    running = check_port(port)
    _stop_for(running, port)
    if running.state == "inferra":
        stop_for_old(running.version, args.answers, port)
        stop_for_old_model(running.version, args.model, MODEL_SINCE, port)
        data = _resolved(Path(running.data))
        if args.data is not None and folder_key(args.data) != folder_key(data):
            _, project = _in_other_folder(args.what, _resolved(args.data), data)
            stop_for_unknown(args.answers, held_by(project), project.name)
            return _shown(port, project.id, project.name, data, False, None, [], args, opener)
    else:
        data = _resolved(args.data if args.data is not None else HOME / "data")
    kind, found = find(args.what, _projects(data), data)
    if running.state == "none" and not CAN_START:
        command = " ".join(shlex.quote(part) for part in start_command(data, _resolved(args.models), port))
        raise Stopped("not_running", "Inferra is not running, and this command starts it only on Windows. Start it "
                      "with the command line in \"command\", then ask again.", command=command)
    update, warnings = None, []
    if kind == "handover":
        from inferra import project_command

        code, made = project_command.run([str(found), "--data", str(data)])
        if code == REFUSED:
            raise Stopped("refused", made["reason"], folder=str(found))
        if code != SUCCESS:
            raise Stopped("failed", f"the project command failed: {made.get('reason', '')}")
        project_id, name, update, warnings = made["project"], made["name"], made["outcome"], made["warnings"]
        held = made.get("answers", [])
    else:
        project_id, name, held = found.id, found.name, held_by(found)
    stop_for_unknown(args.answers, held, name)
    started = running.state == "none"
    if started:
        up = wait_started(start(start_command(data, _resolved(args.models), port)), port)
        if up is None or folder_key(up.data) != folder_key(data):
            raise Stopped("failed", f"Inferra did not start on port {port} within {START_SECONDS:.0f} seconds; the "
                          "window it was started in says why.")
    return _shown(port, project_id, name, data, started, update, warnings, args, opener)


def _chosen_model(port: int, project_id: str, asked: str) -> str:
    """The id of the asked model as the running copy lists it for the project; raises Stopped when it cannot be opened."""
    (_, projects), (_, models) = (_get(port, path, LIST_SECONDS) for path in ("/api/projects", "/api/models"))
    project = next((p for p in json.loads(projects.decode("utf-8")) if p.get("id") == project_id), {})
    return model_to_open(asked, project, json.loads(models.decode("utf-8")))


def _shown(port: int, project_id: str, name: str, data: Path, started: bool, update: str | None, warnings: list,
           args, opener: Callable[[str], object]) -> dict:
    """Wait until the running copy lists the project, with the run args.answers asks for; find the model args.model
    asks for; open the link unless args.link_only; and return the answer, which names the run or the model."""
    if not wait_listed(port, project_id, args.answers):
        what = f"the project {name} ({project_id})" + (f" with the answers of {args.answers}" if args.answers else "")
        raise Stopped("failed", f"the running Inferra does not list {what} after {LIST_SECONDS:.0f} seconds")
    asked = {"answers": args.answers} if args.answers else {"model": _chosen_model(port, project_id, args.model)} if args.model else {}
    run_part = "".join(f"&{name}={quote(value, safe='')}" for name, value in asked.items())
    link = f"http://127.0.0.1:{port}/?project={quote(project_id, safe='')}{run_part}"
    if not args.link_only:
        opener(link)
    return {"ok": True, "outcome": "ready" if args.link_only else "opened", "project": project_id, "name": name,
            "link": link, "started": started, "update": update, "data": str(data), "warnings": list(warnings),
            **asked}


def run(argv: list[str], opener: Callable[[str], object] = webbrowser.open_new_tab,
        lock_folder: Path | None = None) -> tuple[int, dict]:
    """Run the command and return the exit code and the answer; opener opens the link, and the lock file sits in
    lock_folder (the system's temporary folder when None)."""
    try:
        args = _parser().parse_args(argv)
    except WrongArguments as error:
        return FAILURE, {"ok": False, "outcome": "failed", "reason": str(error)}
    except SystemExit as stop:  # --help printed the help and asked to stop
        return (stop.code if isinstance(stop.code, int) else FAILURE), {}
    if not args.what.strip():
        return FAILURE, {"ok": False, "outcome": "failed", "reason": "say which project to open"}
    try:
        port = args.port if args.port is not None else _port(os.environ.get("INFERRA_PORT", str(DEFAULT_PORT)))
    except ValueError:
        return FAILURE, {"ok": False, "outcome": "failed", "reason": "INFERRA_PORT is not a port number"}
    lock = Path(lock_folder or tempfile.gettempdir()) / f"inferra-open-{port}.lock"
    try:
        with held_file(lock, f"Inferra on port {port}", wait=LOCK_SECONDS):
            answer = _open(args, port, opener)
    except LockTimeout:
        answer = Stopped("busy", f"Another request to open a project on port {port} has not finished after "
                         f"{LOCK_SECONDS:.0f} seconds. Ask again later.", port=port).answer()
    except Stopped as stop:
        answer = stop.answer()
    except Exception as error:  # any other failure still answers in JSON, and the traceback goes to the error stream
        log.exception("inferra open failed")
        answer = {"ok": False, "outcome": "failed", "reason": str(error) or type(error).__name__}
    code = SUCCESS if answer["ok"] else FAILURE if answer["outcome"] == "failed" else REFUSED
    return code, answer


def main(argv: list[str]) -> int:
    """Run the command, print its answer, and return the exit code."""
    code, answer = run(argv)
    if answer:
        print_json(answer)
    return code
