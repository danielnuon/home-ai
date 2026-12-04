"""The external heartbeat (spec 12.7, OI-14).

Every 5 minutes the watchdog pings a free Healthchecks.io check over outbound HTTPS, carrying no
data. When the approval gate is down the watchdog cannot alert through it, so it pings the
check's ``/fail`` URL instead and the monitor alerts the Owner (12.4). The ping URL is the
secret ``root.heartbeat_url`` (10.9), entered in Brain's secret form; until it exists the check
is reported as not set up, and tests use a local mock endpoint on 127.0.0.1.
"""

import re
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from aiplatform.audit_logger.chain import Json

INTERVAL = timedelta(minutes=5)
GRACE = timedelta(minutes=15)
"""The monitor alerts after 15 minutes without a ping (12.7) [DEFAULT]; set on the check."""
URL = re.compile(
    r"^(https://hc-ping\.com/[0-9a-f-]{36}|https://hc-ping\.com/[A-Za-z0-9_-]{22}/[a-z0-9-]+"
    r"|http://127\.0\.0\.1:\d{2,5}/[A-Za-z0-9_/-]*)$"
)
"""A Healthchecks.io ping URL (UUID or project ping key with slug), or the local mock."""


def http_get(url: str) -> bool:
    """True when ``GET url`` answers 200 within 10 seconds. Sends nothing but the request."""
    request = urllib.request.Request(url, headers={"User-Agent": "aiplatform-heartbeat"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return bool(response.status == 200)
    except OSError:
        return False


@dataclass
class Heartbeat:
    """Pings on schedule and remembers the last answer."""

    url: Callable[[], str | None]
    get: Callable[[str], bool] = http_get
    last_attempt: datetime | None = None
    last_success: datetime | None = None
    last_signal: str = ""
    failures: int = 0

    def due(self, now: datetime) -> bool:
        """Whether 5 minutes have passed since the last attempt."""
        return self.last_attempt is None or now - self.last_attempt >= INTERVAL

    def ping(self, now: datetime, *, healthy: bool) -> str:
        """Ping once: the plain URL when healthy, ``/fail`` when the gate is down.

        Args:
            now: The time of this attempt.
            healthy: False sends the fail signal.

        Returns:
            ``ok``, ``fail_sent``, ``unreachable`` or ``not_set_up``.
        """
        self.last_attempt = now
        url = self.url()
        if not url or not URL.match(url):
            self.last_signal = "not_set_up"
            return self.last_signal
        target = url if healthy else url.rstrip("/") + "/fail"
        if self.get(target):
            self.failures = 0
            self.last_success = now
            self.last_signal = "ok" if healthy else "fail_sent"
        else:
            self.failures += 1
            self.last_signal = "unreachable"
        return self.last_signal

    def to_json(self) -> Json:
        """For the status file; never the URL, which is a secret."""
        return {
            "last_attempt": _iso(self.last_attempt),
            "last_success": _iso(self.last_success),
            "signal": self.last_signal,
            "failures": self.failures,
        }


def _iso(when: datetime | None) -> str | None:
    return when.isoformat(timespec="seconds") if when else None
