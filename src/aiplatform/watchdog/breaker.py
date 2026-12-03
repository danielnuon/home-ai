"""The crash-loop breaker (spec 12.4): 5 restarts in 10 minutes and a service stays stopped."""

from collections import defaultdict, deque

MAX_RESTARTS = 5
WINDOW_SECONDS = 600.0


class CrashLoopBreaker:
    """Counts each service's restarts in a sliding window."""

    def __init__(self, max_restarts: int = MAX_RESTARTS, window_s: float = WINDOW_SECONDS) -> None:
        """Trip at ``max_restarts`` restarts within ``window_s`` seconds."""
        self.max_restarts = max_restarts
        self.window_s = window_s
        self._restarts: defaultdict[str, deque[float]] = defaultdict(deque)

    def record_restart(self, service: str, at: float) -> bool:
        """Count one restart at monotonic time ``at``; True when it trips the breaker."""
        times = self._restarts[service]
        times.append(at)
        while times and times[0] <= at - self.window_s:
            times.popleft()
        return len(times) >= self.max_restarts

    def recent(self, service: str) -> int:
        """Restarts counted in the current window (for the status file)."""
        return len(self._restarts[service])
