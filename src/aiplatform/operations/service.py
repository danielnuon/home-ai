"""The scheduler daemon's socket and its view of the world (spec 6.2, 12.5, 13).

Brain's user (``aiportal``) and root may call it, one JSON object per line (``aiplatform.ipc``);
anyone else is refused. Each tick the service reads the watchdog's status file for degraded
modes and paused job classes, and the gate's settings for away mode and quiet hours, then lets
the scheduler act. A drive past 75% (the watchdog's ``prune_wanted``) runs the pruning job at
once, at most once an hour.
"""

import json
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from aiplatform.audit_logger.chain import Json
from aiplatform.operations import (
    finance_closes,
    finance_import_child,
    finance_ops,
    finance_recaps,
    monthly_job,
    prune,
)
from aiplatform.operations.modes import BY_ID, paused_by
from aiplatform.operations.schedule import TZ
from aiplatform.operations.scheduler import Conditions, JobRefusedError, Scheduler
from aiplatform.personal import brief_job
from aiplatform.personal.restricted import RESTRICTED_PATH

PRUNE_AGAIN_AFTER = timedelta(hours=1)
VIEW_GRANT = timedelta(minutes=5)
"""How long one passkey step-up opens Finance for (decision 252)."""
OPS_MAX_LINE = 4 * 1024 * 1024
"""The ops socket's longest request line: a 2 MB statement as base64 fits (decision 255)."""
BRAIN_OPS = frozenset(
    {
        "schedule.overview",
        "schedule.pause",
        "schedule.run",
        "schedule.time",
        "operations.status",
        "watchdog.services",
        "backups.overview",
        "prune.plan",
        "prune.discard",
        "briefs.recent",
        "finance.overview",
        "finance.sources",
        "finance.import",
        "finance.closes",
        "finance.close",
        "finance.recaps",
        "finance.recap",
    }
)


def read_json(path: Path) -> Json:
    """A JSON object from ``path``, or an empty one when it is missing or unreadable."""
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


@dataclass
class PrunePlan:
    """A plan the Owner has seen; it is shown, never applied from here (R-52)."""

    id: str
    created_at: datetime
    entries: list[prune.Entry]


@dataclass
class OpsService:
    """What the socket answers and what the loop does each tick."""

    scheduler: Scheduler
    rules: list[prune.Rule]
    watchdog_status: Path
    backup_status: Path
    callers: frozenset[int]
    gate: Callable[[str], Any] | None = None
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    plan: PrunePlan | None = None
    brief_dir: Path = brief_job.BRIEF_DIR
    restricted_path: Path = RESTRICTED_PATH
    monthly_dir: Path = monthly_job.MONTHLY_DIR
    _last_auto_prune: datetime | None = None
    _gate_cache: dict[str, Any] = field(default_factory=dict)
    redeem_view_proof: Callable[[str], bool] | None = None
    """Ask the gate (as root) to spend a passkey proof Brain forwarded for Finance."""
    _view_grant_until: datetime | None = None
    redeem_import_proof: Callable[[str], bool] | None = None
    """Ask the gate (as root) to spend a passkey proof for one statement import (decision 255)."""
    import_statement: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    """Run one import as the store's owner (`finance_import_child.run_as_store_owner`)."""
    _import_lock: threading.Lock = field(default_factory=threading.Lock)

    # The world ---------------------------------------------------------------------------

    def operations(self) -> Json:
        """The watchdog's ``operations`` section."""
        section = read_json(self.watchdog_status).get("operations", {})
        return section if isinstance(section, dict) else {}

    def _gate(self, op: str) -> Any:
        if self.gate is None:
            return None
        try:
            self._gate_cache[op] = self.gate(op)
        except (OSError, RuntimeError, ValueError):
            return self._gate_cache.get(op)
        return self._gate_cache[op]

    def settings(self) -> dict[str, str]:
        """The gate's settings, or the last ones read if the gate is down."""
        values = self._gate("settings")
        return values if isinstance(values, dict) else {}

    def conditions(self) -> Conditions:
        """Away mode, paused classes and degraded modes for the scheduler's tick."""
        degraded = dict(self.operations().get("degraded", {}))
        kill = self._gate("kill_switch")
        if isinstance(kill, dict) and kill.get("all"):
            degraded["kill_switch"] = {}
        return Conditions(
            away=self.settings().get("away_mode") == "on",
            paused_classes=paused_by(degraded),
            modes=frozenset(degraded),
        )

    def tick(self) -> None:
        """One scheduler tick, and the 75% prune when it is wanted."""
        now = self.clock()
        self.scheduler.tick(now)
        if not self.operations().get("prune_wanted"):
            return
        if self._last_auto_prune and now - self._last_auto_prune < PRUNE_AGAIN_AFTER:
            return
        self._last_auto_prune = now
        try:
            self.scheduler.run_now("pruning", now)
        except JobRefusedError:
            return

    # The socket -----------------------------------------------------------------------------

    def handle(self, uid: int, request: Json) -> Json:
        """Answer one request from Brain or the desk."""
        op = request.get("op")
        if uid not in self.callers or op not in BRAIN_OPS:
            return {"ok": False, "error": "refused"}
        try:
            return {"ok": True, "result": self._dispatch(str(op), request)}
        except finance_ops.FinanceStepUpError as exc:
            return {"ok": False, "error": "step_up_required", "message": str(exc)}
        except (
            JobRefusedError,
            finance_ops.FinanceRefusedError,
            finance_import_child.ImportRefusedError,
        ) as exc:
            return {"ok": False, "error": "conflict", "message": str(exc)}

    def _read(self, op: str) -> Any:
        """Answer an operation that changes nothing, or None if ``op`` is not one."""
        readers: dict[str, Callable[[], Any]] = {
            "operations.status": self.status,
            "watchdog.services": lambda: read_json(self.watchdog_status).get("services", {}),
            "backups.overview": self.backups,
            "briefs.recent": lambda: brief_job.recent(self.brief_dir),
        }
        reader = readers.get(op)
        return None if reader is None else reader()

    def _stepped_up(self, settings: dict[str, str], proof: object) -> bool:
        """Whether a Finance read may go ahead as stepped up (decision 252).

        A live view grant counts. Otherwise a proof Brain forwarded is spent at the gate, and
        a good one starts a grant of `VIEW_GRANT` held only in memory. The kill switch ends it.

        Args:
            settings: The gate's settings.
            proof: The ``proof`` field Brain sent, if any.

        Returns:
            True when the read counts as stepped up.
        """
        now = self.clock()
        kill = self._gate("kill_switch")
        if isinstance(kill, dict) and kill.get("all"):
            self._view_grant_until = None
            return False
        if not finance_ops.needs_step_up(settings):
            return False
        if self._view_grant_until is not None and now < self._view_grant_until:
            return True
        self._view_grant_until = None
        if not isinstance(proof, str) or not proof or self.redeem_view_proof is None:
            return False
        if not self.redeem_view_proof(proof):
            return False
        self._view_grant_until = now + VIEW_GRANT
        return True

    def _finance(self, op: str, request: Json) -> Json:
        """Answer a Finance read for Brain (``finance_ops``)."""
        today = self.clock().astimezone(TZ).date()
        principal = str(request.get("principal", ""))
        settings = self.settings()
        stepped_up = self._stepped_up(settings, request.get("proof"))
        if op == "finance.overview":
            return finance_ops.overview(
                principal, settings, path=self.restricted_path, today=today, stepped_up=stepped_up
            )
        if op == "finance.closes":
            return finance_closes.list_closes(
                principal,
                settings,
                path=self.restricted_path,
                folder=self.monthly_dir,
                stepped_up=stepped_up,
            )
        if op == "finance.close":
            return finance_closes.read_close(
                principal,
                str(request.get("month", "")),
                settings,
                path=self.restricted_path,
                folder=self.monthly_dir,
                stepped_up=stepped_up,
            )
        if op == "finance.recaps":
            return finance_recaps.list_recaps(
                principal,
                settings,
                path=self.restricted_path,
                folder=self.monthly_dir,
                stepped_up=stepped_up,
            )
        if op == "finance.recap":
            return finance_recaps.read_recap(
                principal,
                str(request.get("month", "")),
                settings,
                path=self.restricted_path,
                folder=self.monthly_dir,
                stepped_up=stepped_up,
            )
        if op == "finance.sources":
            figure = str(request.get("figure_id", ""))
            return finance_ops.sources(
                principal,
                figure,
                settings,
                path=self.restricted_path,
                today=today,
                stepped_up=stepped_up,
            )
        raise finance_ops.FinanceRefusedError("Unknown request.")

    def _import(self, request: Json) -> Json:
        """Import one statement for Brain, spending a fresh passkey proof (decision 255).

        Every import needs its own proof: the view grant and ``stepup.restricted_views=off``
        open reads only. A kill switch that is on, or whose state the gate never gave, refuses.

        Args:
            request: ``principal``, ``filename``, ``content_base64``, ``account_id`` or
                ``new_account``, and ``proof``.

        Returns:
            The counts `finance_import_child.import_for_page` gives.

        Raises:
            finance_ops.FinanceStepUpError: No proof, or the gate refused it.
            finance_import_child.ImportRefusedError: The kill switch, another import running,
                or the child refused.
        """
        kill = self._gate("kill_switch")
        if not isinstance(kill, dict) or kill.get("all"):
            raise finance_import_child.ImportRefusedError(
                "Imports are stopped while the kill switch is on or the gate is down."
            )
        if self.import_statement is None or self.redeem_import_proof is None:
            raise finance_import_child.ImportRefusedError("Imports aren't set up on this Mac.")
        proof = request.get("proof")
        if not isinstance(proof, str) or not proof or not self.redeem_import_proof(proof):
            raise finance_ops.FinanceStepUpError("Confirm with your passkey to import.")
        if not self._import_lock.acquire(blocking=False):
            raise finance_import_child.ImportRefusedError("Another import is running. Try again.")
        try:
            fields = ("principal", "filename", "content_base64", "account_id", "new_account")
            return self.import_statement({name: request.get(name) for name in fields})
        finally:
            self._import_lock.release()

    def _dispatch(self, op: str, request: Json) -> Any:
        if op == "finance.import":
            return self._import(request)
        if op.startswith("finance."):
            return self._finance(op, request)
        now = self.clock()
        job = str(request.get("job", ""))
        if op == "schedule.pause":
            self.scheduler.set_paused(job, bool(request.get("paused")))
        elif op == "schedule.run":
            self.scheduler.run_now(job, now)
        elif op == "schedule.time":
            self.scheduler.set_time(job, str(request.get("at", "")), now)
        elif op == "prune.plan":
            entries = prune.plan(self.rules)
            self.plan = PrunePlan(f"PP-{secrets.token_hex(2)}", now, entries)
            return self.backups()
        elif op == "prune.discard":
            if self.plan is None:
                msg = "There's no prune plan to discard."
                raise JobRefusedError(msg)
            self.plan = None
            return self.backups()
        elif op != "schedule.overview":
            return self._read(op)
        return self.schedule()

    def schedule(self) -> Json:
        """The Schedule page's data."""
        overview = self.scheduler.overview(self.clock())
        overview["quiet_hours"] = self.settings().get("quiet_hours", "22:00–06:00")
        overview["away"] = self.settings().get("away_mode") == "on"
        return overview

    def status(self) -> Json:
        """The watchdog's readings with each degraded mode's banner, for System and Today."""
        section = self.operations()
        degraded = section.get("degraded", {})
        section["banners"] = [BY_ID[m].banner for m in degraded if m in BY_ID]
        return section

    def backups(self) -> Json:
        """The Backups page's data: the backup in use, runs, retention and the prune plan."""
        history = {
            job: [vars(run) for run in self.scheduler.store.runs(job, 10)]
            for job in ("backup-check", "restore-drill", "pruning")
        }
        plan = None
        if self.plan is not None:
            plan = {
                "id": self.plan.id,
                "created_at": self.plan.created_at.isoformat(timespec="seconds"),
                "entries": [
                    {"path": str(e.path), "action": e.action, "bytes": e.bytes, "rule": e.rule}
                    for e in self.plan.entries
                ],
                "frees": prune.describe_bytes(sum(e.bytes for e in self.plan.entries)),
            }
        return {
            "starter": read_json(self.backup_status),
            "history": history,
            "rules": [{"name": r.name, "root": str(r.root), "days": r.days} for r in self.rules],
            "plan": plan,
        }
