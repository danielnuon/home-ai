"""Lane admission and queues inside the container VM (spec 8.11.2, 10.5).

Each lane has a fixed memory size that it never lends to the other. A container is admitted only
when its class fits the lane's free memory; otherwise it waits in that lane's queue, so work in
one lane never waits behind the other. Within ``development`` the Owner's containers go first;
within ``operations`` interactive captures go first. Running containers are never stopped to
make room. Released services may hold at most ``released_services_max_mb`` of ``development``.
"""

import itertools
import threading
from dataclasses import dataclass, field

from aiplatform.policy import Policy

OPERATIONS_CLASSES = frozenset({"media"})
"""Classes that always run in ``operations``; Pipeline E's ``test`` and ``tool`` go there too."""


def lane_for(cls: str, *, pipeline: str = "") -> str:
    """The lane a container runs in (10.5): ``media`` and Pipeline E's work in ``operations``."""
    return "operations" if cls in OPERATIONS_CLASSES or pipeline == "E" else "development"


@dataclass(order=True)
class Ticket:
    """A request for room in a lane; lower ``rank`` goes first, then arrival order."""

    rank: int
    seq: int
    key: str = field(compare=False)
    cls: str = field(compare=False)
    mem_mb: int = field(compare=False)
    released_service: bool = field(compare=False, default=False)


class LaneFullError(RuntimeError):
    """A container can never fit its lane (its class is larger than the lane or the cap)."""


class Lanes:
    """Admission for both lanes; thread-safe. ``acquire`` blocks until the container fits."""

    def __init__(self, policy: Policy) -> None:
        """Size the lanes from ``policy``."""
        self.policy = policy
        self._used = dict.fromkeys(policy.lanes, 0)
        self._released = 0
        self._queues: dict[str, list[Ticket]] = {lane: [] for lane in policy.lanes}
        self._running: dict[str, tuple[str, Ticket]] = {}
        self._cond = threading.Condition()
        self._seq = itertools.count()

    def used_mb(self, lane: str) -> int:
        """Memory held by running containers in ``lane``."""
        with self._cond:
            return self._used[lane]

    def queued(self, lane: str) -> list[str]:
        """Keys waiting in ``lane``, in the order they will be admitted."""
        with self._cond:
            return [t.key for t in sorted(self._queues[lane])]

    def ticket(
        self, key: str, cls: str, lane: str, *, first: bool = False, released: bool = False
    ) -> Ticket:
        """Queue ``key`` in ``lane``; ``first`` puts it ahead of ordinary work.

        Args:
            key: The container's name.
            cls: Its class.
            lane: Its lane.
            first: The Owner's container (development) or an interactive capture (operations).
            released: A released product's service (17.8), counted against its cap.

        Returns:
            The queued ticket.

        Raises:
            LaneFullError: The class could never fit the lane, or the released-services cap.
        """
        mem = self.policy.classes[cls].mem_mb
        cap = self.policy.lanes[lane]
        if mem > cap.mem_mb or (released and mem > cap.released_services_max_mb):
            msg = f"a {cls} container ({mem}MB) can never fit the {lane} lane"
            raise LaneFullError(msg)
        ticket = Ticket(0 if first else 1, next(self._seq), key, cls, mem, released)
        with self._cond:
            self._queues[lane].append(ticket)
        return ticket

    def _fits(self, lane: str, ticket: Ticket) -> bool:
        cap = self.policy.lanes[lane]
        if self._used[lane] + ticket.mem_mb > cap.mem_mb:
            return False
        return not ticket.released_service or (
            self._released + ticket.mem_mb <= cap.released_services_max_mb
        )

    def try_admit(self, lane: str, ticket: Ticket) -> bool:
        """Admit ``ticket`` if it is at the head of its queue and fits; never waits."""
        with self._cond:
            return self._admit_locked(lane, ticket)

    def _admit_locked(self, lane: str, ticket: Ticket) -> bool:
        queue = sorted(self._queues[lane])
        if not queue or queue[0] is not ticket or not self._fits(lane, ticket):
            return False
        self._queues[lane].remove(ticket)
        self._used[lane] += ticket.mem_mb
        if ticket.released_service:
            self._released += ticket.mem_mb
        self._running[ticket.key] = (lane, ticket)
        return True

    def acquire(self, lane: str, ticket: Ticket, timeout: float | None = None) -> bool:
        """Wait until ``ticket`` is admitted; False on timeout (the ticket is withdrawn)."""
        with self._cond:
            if self._cond.wait_for(lambda: self._admit_locked(lane, ticket), timeout):
                return True
            self._queues[lane].remove(ticket)
            self._cond.notify_all()
            return False

    def release(self, key: str) -> None:
        """Free the memory of a container that has stopped."""
        with self._cond:
            found = self._running.pop(key, None)
            if found is None:
                return
            lane, ticket = found
            self._used[lane] -= ticket.mem_mb
            if ticket.released_service:
                self._released -= ticket.mem_mb
            self._cond.notify_all()
