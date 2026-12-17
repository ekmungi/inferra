"""The run queue: progress, cancelling, groups of runs, and progress through patches."""

import threading
import time

import numpy as np

from inferra.runs import RunManager
from inferra.tiling import Cancelled, detect_in_patches


def test_a_run_reports_its_stage_and_progress_then_goes_idle():
    manager, seen = RunManager(), []

    def work(ticket):
        ticket.stage("finding", "a model")
        ticket.progress(3, 8)
        seen.append(manager.status())
        return "done"

    assert manager.run(work) == "done"
    assert seen[0]["stage"] == "finding" and seen[0]["detail"] == "a model"
    assert (seen[0]["done"], seen[0]["total"]) == (3, 8)
    assert manager.status()["stage"] == "idle"


def test_cancel_stops_the_run_at_its_next_check():
    manager, started, outcome = RunManager(), threading.Event(), {}

    def work(ticket):
        started.set()
        while not ticket():
            time.sleep(0.005)
        raise Cancelled()

    def run():
        try:
            manager.run(work)
            outcome["result"] = "finished"
        except Cancelled:
            outcome["result"] = "cancelled"

    thread = threading.Thread(target=run)
    thread.start()
    started.wait(5)
    manager.cancel()
    thread.join(5)
    assert outcome["result"] == "cancelled"


def test_runs_of_one_group_queue_in_order_and_the_status_lists_the_waiting_ones():
    runs, release, order = RunManager(), threading.Event(), []

    def slow(ticket):
        release.wait(2)
        order.append("a")

    def quick(name):
        return lambda ticket: order.append(name)

    threads = [threading.Thread(target=runs.run, args=(slow,), kwargs={"group": "g1", "label": "a"})]
    threads[0].start()
    time.sleep(0.05)
    for name in ("b", "c"):
        threads.append(threading.Thread(target=runs.run, args=(quick(name),), kwargs={"group": "g1", "label": name}))
        threads[-1].start()
        time.sleep(0.05)
    status = runs.status()
    release.set()
    for t in threads:
        t.join(3)
    assert order == ["a", "b", "c"]  # every pane of one press runs, first come first served
    assert status["model"] == "a" and status["waiting"] == ["b", "c"]
    assert runs.status()["stage"] == "idle" and runs.status()["waiting"] == []


def test_a_new_group_stops_the_older_groups_runs_waiting_or_running():
    runs, outcomes = RunManager(), {}

    def until_cancelled(ticket):
        while not ticket():
            time.sleep(0.01)
        raise Cancelled()

    def record(name, work, group):
        try:
            runs.run(work, group=group, label=name)
            outcomes[name] = "done"
        except Cancelled:
            outcomes[name] = "cancelled"

    old = [threading.Thread(target=record, args=(n, until_cancelled, "g1")) for n in ("a", "b")]
    for t in old:
        t.start()
        time.sleep(0.05)
    new = threading.Thread(target=record, args=("c", lambda ticket: None, "g2"))
    new.start()
    for t in [*old, new]:
        t.join(3)
    assert outcomes == {"a": "cancelled", "b": "cancelled", "c": "done"}


def _start(manager, name, outcome, started=None, until=None):
    """Start a run of that name in the group "press"; it works until until is set or it is cancelled."""
    def work(ticket):
        if started:
            started.set()
        while not (until and until.is_set()):
            if ticket():
                raise Cancelled()
            time.sleep(0.005)
        return "finished"

    def run():
        try:
            outcome[name] = manager.run(work, group="press", label=name, name=name)
        except Cancelled:
            outcome[name] = "cancelled"

    thread = threading.Thread(target=run)
    thread.start()
    return thread


def test_a_cancel_that_names_a_waiting_run_leaves_the_running_one_alone():
    manager, started, until, outcome = RunManager(), threading.Event(), threading.Event(), {}
    first = _start(manager, "first", outcome, started, until)
    started.wait(5)
    second = _start(manager, "second", outcome, until=until)
    while len(manager.status()["waiting"]) < 1:
        time.sleep(0.005)
    manager.cancel("second")
    second.join(5)
    until.set()
    first.join(5)
    assert outcome == {"first": "finished", "second": "cancelled"}


def test_a_cancel_that_names_the_running_run_lets_the_next_one_go_on():
    manager, started, until, outcome = RunManager(), threading.Event(), threading.Event(), {}
    first = _start(manager, "first", outcome, started)
    started.wait(5)
    second = _start(manager, "second", outcome, until=until)
    manager.cancel("first")
    first.join(5)
    until.set()
    second.join(5)
    assert outcome == {"first": "cancelled", "second": "finished"}


def test_a_run_whose_cancel_came_first_never_starts():
    manager, outcome, until = RunManager(), {}, threading.Event()
    until.set()
    manager.cancel("late")
    _start(manager, "late", outcome, until=until).join(5)
    assert outcome == {"late": "cancelled"}


def test_patches_cover_a_large_picture_and_report_progress():
    reports = []

    class Ticket:
        def __call__(self):
            return False

        def progress(self, done, total):
            reports.append((done, total))

    def one_per_patch(batch):
        return [[{"x": 128.0, "y": 128.0, "cls": "c", "box": [120, 120, 136, 136]}] for _ in batch]

    found = detect_in_patches(np.zeros((600, 600, 3), np.uint8), one_per_patch, patch=256, margin=16, batch_size=4,
                              cancel=Ticket())
    assert reports[-1][0] == reports[-1][1] and len(reports) == -(-reports[-1][1] // 4)
    assert len(found) == reports[-1][1]  # each patch's centre lies in its own part of the picture
    assert all(f["box"][0] == f["x"] - 8 for f in found)  # boxes move with their points
