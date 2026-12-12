"""`inferra open <what>`: who answers on the port, which project is meant, and the one-line answer with its exit code.

The running Inferra here is the real app served in a thread on a free port with temporary folders; programs that are
not Inferra are small stand-in servers. No test uses port 8800 or the home folder's Inferra folders.
"""

import json
import socket
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import uvicorn

from conftest import snapshot
from handover_kit import change_manifest, make_handover
from inferra import open_command
from inferra.file_lock import held_file
from inferra.project_command import run as run_project
from inferra.project_list import new_project_folder
from inferra.server import create_app


def free_port() -> int:
    """A port nothing listens on at this moment."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@contextmanager
def serving(data, models, port):
    """Inferra's app served on the port in a thread until the block ends."""
    server = uvicorn.Server(uvicorn.Config(create_app(data, models, "cpu"), host="127.0.0.1", port=port,
                                           log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started
    try:
        yield
    finally:
        server.should_exit = True
        thread.join(10)


@contextmanager
def answering(status, body):
    """A program that is not Inferra 0.5, answering every request with the status and body."""

    class Fixed(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Fixed)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    """Short waits, so the tests of waiting run in a moment."""
    monkeypatch.setattr(open_command, "BUSY_SECONDS", 0.6)
    monkeypatch.setattr(open_command, "ANSWER_SECONDS", 0.3)
    monkeypatch.setattr(open_command, "LIST_SECONDS", 3.0)
    monkeypatch.setattr(open_command, "LOCK_SECONDS", 0.5)
    monkeypatch.setattr(open_command, "START_SECONDS", 20.0)


@pytest.fixture()
def running(tmp_path):
    """A running Inferra on a free port, with the projects Plaques and Colonies in its data folder."""
    data, models = tmp_path / "data", tmp_path / "models"
    new_project_folder(data, "Plaques", "20261201a")
    new_project_folder(data, "Colonies", "20261201b")
    models.mkdir()
    port = free_port()
    with serving(data, models, port):
        yield port, data


def opening(tmp_path, *argv):
    """Run the command with its lock in tmp_path; the exit code, the answer and the links it opened."""
    opened = []
    code, answer = open_command.run([*map(str, argv)], opener=opened.append, lock_folder=tmp_path)
    return code, answer, opened


def test_a_name_opens_the_project_in_the_running_inferra(tmp_path, running):
    port, data = running
    code, answer, opened = opening(tmp_path, "colonies", "--port", port)
    link = f"http://127.0.0.1:{port}/?project=20261201b"
    assert (code, opened) == (0, [link])
    assert answer == {"ok": True, "outcome": "opened", "project": "20261201b", "name": "Colonies", "link": link,
                      "started": False, "update": None, "data": str(data.resolve()), "warnings": []}
    code, answer, opened = opening(tmp_path, "20261201a", "--port", port, "--link-only")
    assert (code, answer["outcome"], answer["name"], opened) == (0, "ready", "Plaques", [])


def test_a_hand_over_folder_becomes_a_project_the_running_inferra_lists_and_a_second_run_writes_nothing(
        tmp_path, running):
    port, data = running
    make_handover(tmp_path / "artifacts")
    code, answer, _ = opening(tmp_path, tmp_path / "artifacts", "--port", port, "--link-only")
    assert (code, answer["outcome"], answer["update"], answer["started"]) == (0, "ready", "created", False)
    assert answer["name"] == "Plaque study: plates" and answer["link"].endswith(f"?project={answer['project']}")
    before = snapshot(tmp_path / "artifacts"), snapshot(data)
    code, again, _ = opening(tmp_path, tmp_path / "artifacts" / "exports" / "inferra", "--port", port, "--link-only")
    assert (code, again["update"], again["project"]) == (0, "unchanged", answer["project"])
    assert (snapshot(tmp_path / "artifacts"), snapshot(data)) == before


def test_another_data_folder_than_the_running_one_opens_there_only_what_the_running_one_lists(tmp_path, running):
    port, data = running
    other = tmp_path / "other"
    new_project_folder(other, "Wells", "20261201c")
    handover = make_handover(tmp_path / "artifacts")
    before = snapshot(other), snapshot(data)
    code, answer, _ = opening(tmp_path, handover, "--port", port, "--data", other)
    assert (code, answer["outcome"]) == (2, "needs_restart") and (snapshot(other), snapshot(data)) == before
    assert (answer["data"], answer["running_data"]) == (str(other.resolve()), str(data.resolve()))
    code, answer, opened = opening(tmp_path, "Colonies", "--port", port, "--data", other)
    assert (code, answer["outcome"], answer["data"], len(opened)) == (0, "opened", str(data.resolve()), 1)
    assert opening(tmp_path, "Wells", "--port", port, "--data", other)[1]["outcome"] == "needs_restart"
    code, answer, _ = opening(tmp_path, "bees", "--port", port, "--data", other)
    assert (code, answer["outcome"], answer["running_data"]) == (2, "not_found", str(data.resolve()))
    assert sorted(answer["names"]) == ["Colonies", "Plaques", "Wells"]
    same = opening(tmp_path, "Plaques", "--port", port, "--data", str(data) + "/")[1]
    assert same["outcome"] == "opened"


def test_choices_unready_exports_refusals_and_unknown_names_answer_with_code_2(tmp_path, running):
    port, data = running
    code, answer, opened = opening(tmp_path, "s", "--port", port)
    assert (code, answer["outcome"], len(answer["choices"]), opened) == (2, "needs_choice", 2, [])
    unready = tmp_path / "half" / "exports" / "inferra"
    unready.mkdir(parents=True)
    code, answer, _ = opening(tmp_path, tmp_path / "half", "--port", port)
    assert (code, answer["outcome"], answer["folder"]) == (2, "export_not_ready", str(unready.resolve()))
    handover = make_handover(tmp_path / "artifacts")
    change_manifest(handover, lambda m: m.update(format=99))
    before = snapshot(data)
    code, answer, _ = opening(tmp_path, handover, "--port", port)
    assert (code, answer["outcome"], answer["folder"]) == (2, "refused", str(handover.resolve()))
    assert answer["ok"] is False and snapshot(data) == before
    assert answer["reason"] == run_project([str(handover), "--data", str(data)])[1]["reason"]
    code, answer, _ = opening(tmp_path, "bees", "--port", port)
    assert (code, answer["outcome"], sorted(answer["names"])) == (2, "not_found", ["Colonies", "Plaques"])
    assert "running_data" not in answer


@pytest.mark.parametrize(("status", "body", "outcome"), [
    (200, json.dumps({"version": "0.4.0"}), "old_inferra"),
    (404, "<html>not here</html>", "port_taken"),
    (200, json.dumps({"version": "0.5.0", "data": ""}), "port_taken"),
    (200, "[]", "port_taken")])
def test_a_port_held_by_something_other_than_inferra_0_5_is_named(tmp_path, status, body, outcome):
    with answering(status, body) as port:
        code, answer, _ = opening(tmp_path, "Plaques", "--port", port, "--data", tmp_path / "data")
    assert (code, answer["outcome"], answer["port"], answer["ok"]) == (2, outcome, port, False)
    if outcome == "old_inferra":
        assert answer["version"] == "0.4.0"
    assert not (tmp_path / "data").exists()


def test_a_port_that_takes_the_connection_and_stays_silent_is_asked_again_then_busy(tmp_path):
    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen(8)
        port = silent.getsockname()[1]
        began = time.monotonic()
        code, answer, _ = opening(tmp_path, "Plaques", "--port", port, "--data", tmp_path / "data")
    assert (code, answer["outcome"], answer["port"]) == (2, "port_busy", port)
    assert time.monotonic() - began >= open_command.BUSY_SECONDS


def test_nothing_on_the_port_starts_inferra_with_the_folders_and_port(tmp_path, monkeypatch):
    port, data, models = free_port(), tmp_path / "data", tmp_path / "models"
    models.mkdir()
    commands = []

    class Started:
        def poll(self):
            return None

    with serving_later() as later:
        def start(command):
            commands.append(command)
            later(data, models, port)
            return Started()

        monkeypatch.setattr(open_command, "start", start)
        make_handover(tmp_path / "artifacts")
        code, answer, opened = opening(tmp_path, tmp_path / "artifacts", "--port", port, "--data", data,
                                       "--models", models)
    assert (code, answer["outcome"], answer["started"], answer["update"]) == (0, "opened", True, "created")
    assert opened == [answer["link"]]
    assert commands == [[sys.executable, "-I", "-m", "inferra", "--data", str(data.resolve()), "--models",
                         str(models.resolve()), "--port", str(port), "--no-browser", "--pause-on-error"]]


@contextmanager
def serving_later():
    """A way to start Inferra's app in a thread from inside the command, stopped when the block ends."""
    from contextlib import ExitStack

    with ExitStack() as stack:
        yield lambda data, models, port: stack.enter_context(serving(data, models, port))


def test_a_started_inferra_that_ends_before_it_answers_fails_with_code_1(tmp_path, monkeypatch):
    import subprocess

    monkeypatch.setattr(open_command, "start", lambda command: subprocess.Popen([sys.executable, "-c", "pass"]))
    new_project_folder(tmp_path / "data", "Plaques", "20261201a")
    code, answer, opened = opening(tmp_path, "Plaques", "--port", free_port(), "--data", tmp_path / "data")
    assert (code, answer["ok"], answer["outcome"], opened) == (1, False, "failed", [])
    assert answer["reason"]


def test_where_the_command_cannot_start_inferra_it_gives_the_command_line_and_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(open_command, "CAN_START", False)
    monkeypatch.setattr(open_command, "start", lambda command: pytest.fail("started"))
    make_handover(tmp_path / "artifacts")
    port = free_port()
    code, answer, _ = opening(tmp_path, tmp_path / "artifacts", "--port", port, "--data", tmp_path / "data")
    assert (code, answer["outcome"]) == (2, "not_running")
    assert f"--port {port}" in answer["command"] and answer["command"].endswith("--no-browser --pause-on-error")
    assert not (tmp_path / "data").exists()


def test_a_second_request_for_the_same_port_waits_for_the_first_then_answers_busy(tmp_path):
    port = free_port()
    with held_file(tmp_path / f"inferra-open-{port}.lock", "the first request"):
        code, answer, _ = opening(tmp_path, "Plaques", "--port", port, "--data", tmp_path / "data")
    assert (code, answer["outcome"], answer["port"]) == (2, "busy", port)


def test_wrong_arguments_fail_with_code_1(tmp_path, monkeypatch):
    assert opening(tmp_path)[0] == 1
    assert opening(tmp_path, "Plaques", "--port", "0")[0] == 1
    assert opening(tmp_path, " ", "--port", "9")[1]["outcome"] == "failed"
    monkeypatch.setenv("INFERRA_PORT", "not a port")
    code, answer, _ = opening(tmp_path, "Plaques")
    assert (code, answer["outcome"]) == (1, "failed") and "INFERRA_PORT" in answer["reason"]


@contextmanager
def trickling():
    """A program that takes every connection, sends its headers, then one byte of its body every 0.2 seconds."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(8)
    stop = threading.Event()

    def answer(connection):
        with connection:
            try:
                connection.recv(4096)
                connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 200\r\n\r\n")
                for _ in range(200):
                    if stop.is_set():
                        return
                    connection.sendall(b" ")
                    time.sleep(0.2)
            except OSError:
                return

    def serve():
        while not stop.is_set():
            try:
                connection, _ = listener.accept()
            except OSError:
                return
            threading.Thread(target=answer, args=(connection,), daemon=True).start()

    threading.Thread(target=serve, daemon=True).start()
    try:
        yield listener.getsockname()[1]
    finally:
        stop.set()
        listener.close()


def test_a_port_that_answers_too_slowly_counts_as_silent_and_then_busy(tmp_path):
    with trickling() as port:
        began = time.monotonic()
        assert open_command.check_port(port).state == "silent"
        assert time.monotonic() - began < open_command.BUSY_SECONDS + 2
        code, answer, _ = opening(tmp_path, "Plaques", "--port", port, "--data", tmp_path / "data")
    assert (code, answer["outcome"]) == (2, "port_busy")


def test_the_wait_for_the_project_list_is_bounded_in_all(tmp_path):
    with trickling() as port:
        began = time.monotonic()
        assert open_command.wait_listed(port, "20261201a") is False
        assert time.monotonic() - began < open_command.LIST_SECONDS + 2


def test_a_proxy_in_the_environment_is_not_used(tmp_path, running, monkeypatch):
    port, _ = running
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    code, answer, _ = opening(tmp_path, "Colonies", "--port", port, "--link-only")
    assert (code, answer["outcome"]) == (0, "ready")


def test_two_requests_at_once_start_one_inferra(tmp_path, monkeypatch):
    port, data, models = free_port(), tmp_path / "data", tmp_path / "models"
    models.mkdir()
    new_project_folder(data, "Plaques", "20261201a")
    starts = []

    class Started:
        def poll(self):
            return None

    with serving_later() as later:
        def start(command):
            starts.append(command)
            later(data, models, port)
            return Started()

        monkeypatch.setattr(open_command, "start", start)
        monkeypatch.setattr(open_command, "LOCK_SECONDS", 60.0)
        answers = []
        both = [threading.Thread(target=lambda: answers.append(opening(tmp_path, "Plaques", "--port", port, "--data",
                                                                         data, "--link-only")[:2])) for _ in range(2)]
        for thread in both:
            thread.start()
        for thread in both:
            thread.join(120)
    assert len(starts) == 1
    assert sorted((code, answer["outcome"], answer["started"]) for code, answer in answers) == [
        (0, "ready", False), (0, "ready", True)]


def test_a_name_that_only_the_other_data_folder_lists_twice_still_needs_a_restart(tmp_path, running):
    port, _ = running
    other = tmp_path / "other"
    new_project_folder(other, "Wells A", "20261201c")
    new_project_folder(other, "Wells B", "20261201d")
    code, answer, _ = opening(tmp_path, "wells", "--port", port, "--data", other)
    assert (code, answer["outcome"]) == (2, "needs_restart")


def test_a_changed_export_is_updated_and_the_running_inferra_shows_it_when_the_command_returns(tmp_path, running):
    port, _ = running
    handover = make_handover(tmp_path / "artifacts", pictures=3)
    first = opening(tmp_path, handover, "--port", port, "--link-only")[1]

    def two_pictures(manifest):
        manifest["pictures"] = manifest["pictures"][:2]
        manifest["revision"] = "b" * 64

    change_manifest(handover, two_pictures)
    code, answer, _ = opening(tmp_path, handover, "--port", port, "--link-only")
    assert (code, answer["update"], answer["project"]) == (0, "updated", first["project"])
    status, body = open_command._get(port, f"/api/media?project={answer['project']}", 5)
    assert status == 200 and len(json.loads(body)) == 2
