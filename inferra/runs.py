"""Model runs, one at a time and first come, first served (a graphics card runs one model well at a time).

A run may belong to a group: the runs of one press of Run, one per pane. Runs of the same
group queue behind each other; a run of a new group, a run without a group, or a cancel stops
every older run, waiting or running. A cancel that names one run stops that run alone. A background
run joins the queue without stopping anything and is never stopped. The run in progress reports its stage and how many units of how many are
done, and the status lists the runs still waiting, so the page can show which pane waits for which.
"""

from __future__ import annotations

import itertools
import threading
from collections import deque
from collections.abc import Callable
from typing import TypeVar

from inferra.tiling import Cancelled

T = TypeVar("T")
WAIT_CHECK_S = 0.1  # how often a waiting run checks whether it was cancelled
EARLY_CANCELS = 64  # names of runs cancelled before they arrived that are remembered; the newest replace the oldest


class Ticket:
    """Handed to a run as its cancel function: call it to learn whether the run should stop.

    It also carries stage() and progress(), which the run calls to report what it is doing.
    """

    def __init__(
        self, manager: RunManager, number: int, generation: int | None, label: str, name: str | None = None,
    ) -> None:
        self._manager, self.number, self.generation, self.label, self.name = manager, number, generation, label, name
        self.stopped = False  # set by a cancel that names this run

    def __call__(self) -> bool:
        """True once a newer group, a run without a group, a cancel, or a cancel of this run has been asked for.

        Always False for a background run, whose generation is None.
        """
        return self.generation is not None and (self.stopped or self._manager._generation != self.generation)

    def stage(self, name: str, detail: str = "") -> None:
        """Report a new stage, such as "loading", "reading" or "finding"; resets the progress."""
        self._manager._report(self.number, {"stage": name, "detail": detail, "done": 0, "total": 0})

    def progress(self, done: int, total: int) -> None:
        """Report how many units of the current stage are done."""
        self._manager._report(self.number, {"done": done, "total": total})


class RunManager:
    """Serialises runs in arrival order and stops older runs when a newer group starts."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._numbers = itertools.count(1)
        self._generation = 0
        self._group: str | None = None
        self._early: deque[str] = deque(maxlen=EARLY_CANCELS)
        self._queue: list[Ticket] = []  # the running ticket first, then the waiting ones in order
        self._status: dict = {"run": 0, "stage": "idle", "detail": "", "done": 0, "total": 0, "model": ""}

    def run(
        self, work: Callable[[Ticket], T], stage: str = "waiting", group: str | None = None, label: str = "",
        background: bool = False, name: str | None = None,
    ) -> T:
        """Run work(ticket) once every earlier run has finished. Raises Cancelled if it is superseded.

        group joins the runs of one press of Run; label (the model id) names the run in the
        status; name, unique to the run, lets cancel() stop it alone. Calling the ticket returns True once the
        run should stop; work should check it between batches and raise Cancelled. background queues the run without stopping any other,
        and nothing stops it.
        """
        with self._cond:
            if not background and (group is None or group != self._group):
                self._generation += 1  # every older run, waiting or running, now stops
                self._group = group
            ticket = Ticket(self, next(self._numbers), None if background else self._generation, label, name)
            ticket.stopped = name is not None and name in self._early
            self._queue.append(ticket)
            self._cond.notify_all()
        ticket.stage(stage)
        try:
            with self._cond:
                while self._queue[0] is not ticket:
                    if ticket():
                        raise Cancelled()
                    self._cond.wait(WAIT_CHECK_S)
            if ticket():
                raise Cancelled()
            ticket.stage("running")
            return work(ticket)
        finally:
            with self._cond:
                was_head = self._queue[0] is ticket
                self._queue.remove(ticket)
                if was_head:  # the next run in line takes over the status until it reports its own stage
                    after = self._queue[0].number if self._queue else ticket.number
                    stage = "waiting" if self._queue else "idle"
                    self._status = {**self._status, "run": after, "stage": stage, "detail": "", "done": 0, "total": 0}
                self._cond.notify_all()

    def cancel(self, name: str | None = None) -> None:
        """Stop every run, waiting or in progress, at its next check; with a name, only the run of that name. A run whose
        cancel overtook it on the way here stops when it arrives."""
        with self._cond:
            if name is None:
                self._generation += 1
                self._group = None
            else:
                self._early.append(name)
                for ticket in self._queue:
                    ticket.stopped = ticket.stopped or ticket.name == name
            self._cond.notify_all()

    def status(self) -> dict:
        """The run in progress {"run", "stage", "detail", "done", "total", "model"} and "waiting", the
        labels of the runs still queued behind it, in order."""
        with self._cond:
            waiting = [t.label for t in self._queue[1:] if not t()]
            running = self._queue[0].label if self._queue else ""
            return {**self._status, "model": running if self._status["stage"] != "idle" else "", "waiting": waiting}

    def _report(self, number: int, fields: dict) -> None:
        """Update the status, but only from the run at the head of the queue (the one running)."""
        with self._cond:
            if self._queue and self._queue[0].number == number:
                self._status = {**self._status, **fields, "run": number}
