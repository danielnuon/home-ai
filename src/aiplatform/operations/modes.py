"""Degraded modes (spec 12.3): which are in force, since when, and what each one pauses.

The watchdog detects most of them each tick and sets or clears them here. A drill (Phase 8's
exit criterion, "each degraded mode entered and cleared on purpose") sets one by hand; a drilled
mode stays until it is cleared by hand, whatever detection says, so a drill is never cut short
by a healthy reading. Every change is audited.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from aiplatform.audit_logger.chain import Json
from aiplatform.audit_logger.client import AuditSink


@dataclass(frozen=True)
class ModeInfo:
    """One row of 12.3."""

    id: str
    banner: str
    detected_by: str
    pauses: frozenset[str]
    """Job classes (``schedule.JOB_CLASSES``) that wait while the mode is in force."""


_PIPELINES = frozenset({"maintenance", "engineering", "selector", "personal_batch"})

CATALOG: tuple[ModeInfo, ...] = (
    ModeInfo(
        "no_owner_session",
        "Nobody is logged in to the Mac: local models and containers are off. Log in.",
        "watchdog",
        _PIPELINES,
    ),
    ModeInfo(
        "drive_missing",
        "The working drive is missing: chat runs on the fallback model and repositories wait.",
        "mount wrapper",
        _PIPELINES,
    ),
    ModeInfo(
        "colima_down",
        "Containers are down: code, CI, OCR and transcription wait.",
        "tool server health check",
        frozenset({"maintenance", "engineering"}),
    ),
    ModeInfo(
        "cloud_down",
        "Cloud models are unavailable; everything runs locally.",
        "model router",
        frozenset(),
    ),
    ModeInfo(
        "connector_down",
        "A calendar or email account can't be reached; answers use the last sync.",
        "connector service",
        frozenset(),
    ),
    ModeInfo(
        "discord_down",
        "Discord is down: use Brain for approvals and chat.",
        "gate",
        frozenset(),
    ),
    ModeInfo(
        "memory_warning",
        "Memory pressure: background jobs and document batches are paused.",
        "watchdog",
        frozenset({"background", "personal_batch"}),
    ),
    ModeInfo(
        "memory_critical",
        "Memory pressure is critical: batch work is stopped; chat and development continue.",
        "watchdog",
        frozenset({"background", "personal_batch", "selector", "maintenance", "engineering"}),
    ),
    ModeInfo(
        "thermal_serious",
        "The Mac is hot: background jobs, downloads and selector runs are paused.",
        "watchdog",
        frozenset({"background", "selector", "personal_batch"}),
    ),
    ModeInfo(
        "thermal_critical",
        "The Mac is very hot: batch generation is stopped and no new container starts.",
        "watchdog",
        frozenset({"background", "selector", "personal_batch", "maintenance", "engineering"}),
    ),
    ModeInfo(
        "disk_filling",
        "A drive is over 85% used: model downloads and new selector candidates are paused.",
        "watchdog",
        frozenset({"selector"}),
    ),
    ModeInfo(
        "disk_hold",
        "A drive is over 90% used: new work items wait; running work and backups continue.",
        "watchdog",
        frozenset({"selector", "maintenance", "engineering"}),
    ),
    ModeInfo(
        "disk_critical",
        "A drive is over 95% used: only chat, running containers and backups continue.",
        "watchdog",
        frozenset({"selector", "maintenance", "engineering", "personal_batch", "drill"}),
    ),
    ModeInfo(
        "gate_down",
        "The approval gate is down: approvals and settings wait. Stop at the desk if needed.",
        "watchdog",
        frozenset(),
    ),
    ModeInfo(
        "kill_switch",
        "Everything is stopped. Resume from Brain with your passkey.",
        "gate",
        _PIPELINES,
    ),
    ModeInfo(
        "off_grid",
        "The internet is down: local models and Brain work; Discord and connectors wait.",
        "watchdog",
        frozenset({"selector", "maintenance", "engineering"}),
    ),
)
BY_ID = {m.id: m for m in CATALOG}


@dataclass
class Entry:
    """A mode in force."""

    since: str
    drill: bool
    detail: str


class DegradedModes:
    """The modes in force, kept by the watchdog and written to its status file."""

    def __init__(self, audit: AuditSink, now: Callable[[], datetime] | None = None) -> None:
        """Audit through ``audit``; read the time from ``now``."""
        self.audit = audit
        self.now = now or (lambda: datetime.now(UTC))
        self.active: dict[str, Entry] = {}

    def set(self, mode_id: str, on: bool, *, detail: str = "", drill: bool = False) -> bool:
        """Enter or clear a mode.

        Args:
            mode_id: A mode from 12.3.
            on: True enters it, False clears it.
            detail: Why, for the audit record.
            drill: Entered or cleared on purpose at the desk.

        Returns:
            Whether anything changed.

        Raises:
            KeyError: No such mode in 12.3.
        """
        if mode_id not in BY_ID:
            raise KeyError(mode_id)
        if on == (mode_id in self.active):
            return False
        if on:
            since = self.now().isoformat(timespec="seconds")
            self.active[mode_id] = Entry(since=since, drill=drill, detail=detail)
        else:
            del self.active[mode_id]
        self.audit.emit(
            {
                "event": "degraded_mode",
                "component": "operations",
                "target": mode_id,
                "result": "entered" if on else "cleared",
                "detail": {"drill": drill, "why": detail},
            }
        )
        return True

    def sync(self, detected: dict[str, bool]) -> None:
        """Follow detection for every mode it covers, leaving drilled modes alone."""
        for mode_id, on in detected.items():
            entry = self.active.get(mode_id)
            if entry is not None and entry.drill:
                continue
            self.set(mode_id, on)

    def paused_classes(self) -> dict[str, str]:
        """Each paused job class, with the mode that pauses it."""
        return paused_by(dict.fromkeys(self.active))

    def to_json(self) -> Json:
        """The modes in force, for the status file."""
        return {
            mode_id: {"since": e.since, "drill": e.drill, "detail": e.detail}
            for mode_id, e in self.active.items()
        }

    def restore(self, saved: object) -> None:
        """Take back the modes a previous run wrote, so a restart keeps a drill in force."""
        if not isinstance(saved, dict):
            return
        for mode_id, entry in saved.items():
            if mode_id in BY_ID and isinstance(entry, dict):
                self.active[mode_id] = Entry(
                    since=str(entry.get("since", "")),
                    drill=bool(entry.get("drill")),
                    detail=str(entry.get("detail", "")),
                )


def paused_by(modes: dict[str, object]) -> dict[str, str]:
    """Paused job classes from a status file's ``degraded`` section, for the scheduler."""
    paused: dict[str, str] = {}
    for mode_id in modes:
        info = BY_ID.get(mode_id)
        if info is None:
            continue
        for job_class in info.pauses:
            paused.setdefault(job_class, mode_id)
    return paused
