"""The jobs this release can run (spec 12.5). Each is fixed in code, like the watchdog's actions.

Built in Phase 8: the nightly backup with the audit-chain check (13, taking the job over from
the Phase 0 starter LaunchDaemon), weekly pruning and retention (12.6, 13.7), and the
first-Sunday restore drill (13.5). Phase 9 adds the 06:15 daily brief (20.13). The other jobs in
``schedule.yaml`` belong to later phases and stay listed as not built until their runners exist.
"""

import json
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from aiplatform.audit_logger.chain import verify_file
from aiplatform.operations import monthly_job, prune
from aiplatform.operations.schedule import TZ
from aiplatform.operations.scheduler import RunContext, Runner
from aiplatform.personal import brief_job
from aiplatform.personal.brief_inputs import TASKS_DB, GateCall, Sources
from aiplatform.personal.restricted import RESTRICTED_PATH
from aiplatform.personal.store import DEFAULT_PATH as PERSONAL_DB

BACKUP_SCRIPT = Path("/opt/aiplatform/bin/starter-backup.sh")
BACKUP_STATUS = Path("/var/log/aiplatform/phase0/starter-backup-last.json")
DRILL_SCRIPT = Path("/opt/aiplatform/current/src/scripts/phase0/70-restore-test.sh")
BACKGROUND = ("/usr/sbin/taskpolicy", "-b")
"""Background priority class with throttled I/O (8.11.3, 8.11.6)."""


class JobFailedError(RuntimeError):
    """A job ran and did not succeed; the message is its one-line outcome."""


type Command = Callable[[Sequence[str], float | None], int]


def run_command(argv: Sequence[str], timeout: float | None) -> int:
    """Run ``argv`` with no shell; the exit code, or 124 on timeout."""
    try:
        return subprocess.run(list(argv), timeout=timeout, check=False).returncode
    except subprocess.TimeoutExpired:
        return 124


@dataclass(frozen=True)
class Paths:
    """Where the jobs find their scripts and files on this Mac."""

    audit_log: Path
    data_root: Path
    log_root: Path = Path("/var/log/aiplatform")
    backup_script: Path = BACKUP_SCRIPT
    backup_status: Path = BACKUP_STATUS
    drill_script: Path = DRILL_SCRIPT
    personal_db: Path = PERSONAL_DB
    brief_dir: Path = brief_job.BRIEF_DIR
    tasks_db: Path = TASKS_DB
    restricted_db: Path = RESTRICTED_PATH
    monthly_dir: Path = monthly_job.MONTHLY_DIR


def _timeout(context: RunContext) -> float | None:
    if context.deadline is None:
        return None
    return max(60.0, (context.deadline - context.started).total_seconds())


def backup_runner(paths: Paths, command: Command = run_command) -> Runner:
    """Back up now at background priority, then verify the audit chain (13; 12.5 daily 00:00)."""

    def run(context: RunContext) -> str:
        code = command([*BACKGROUND, str(paths.backup_script), "--now"], _timeout(context))
        try:
            status = json.loads(paths.backup_status.read_text())
        except (OSError, ValueError):
            status = {}
        if code != 0 or status.get("result") != "ok":
            msg = f"backup failed (exit {code}, {status.get('result', 'no status')})"
            raise JobFailedError(msg)
        chain = verify_file(paths.audit_log)
        if not chain.ok:
            msg = f"backup ok ({status.get('mode')}); audit chain broken at line {chain.line}"
            raise JobFailedError(msg)
        return f"backup ok ({status.get('mode')}); audit chain verified"

    return run


def prune_runner(paths: Paths) -> Runner:
    """Plan and apply the retention rules (12.6, 13.7)."""

    def run(_context: RunContext) -> str:
        rules = prune.default_rules(paths.data_root, paths.log_root)
        changed, freed = prune.apply(prune.plan(rules), rules)
        return f"{changed} files, {prune.describe_bytes(freed)} freed"

    return run


def drill_runner(paths: Paths, command: Command = run_command) -> Runner:
    """Restore into a scratch folder and compare byte for byte (13.5; first Sunday 06:30)."""

    def run(context: RunContext) -> str:
        code = command([str(paths.drill_script)], _timeout(context))
        if code != 0:
            msg = f"restore drill failed (exit {code}); evidence in /var/log/aiplatform/phase0"
            raise JobFailedError(msg)
        return "restore drill passed; evidence in /var/log/aiplatform/phase0"

    return run


def daily_brief_runner(paths: Paths, gate: GateCall | None = None) -> Runner:
    """Collect and file today's brief (20.13; daily 06:15).

    ``gate`` is the gate client's ``call``, for approvals waiting and away mode; threads come
    from ``paths.tasks_db`` (decision 231).
    """
    sources = Sources(gate=gate, tasks_db=paths.tasks_db)

    def run(context: RunContext) -> str:
        today = context.started.astimezone(TZ).date()
        return brief_job.run_daily(
            today, db=paths.personal_db, folder=paths.brief_dir, sources=sources
        )

    return run


def weekly_review_runner(paths: Paths) -> Runner:
    """Collect and file the weekly review from ``personal.db`` (20.13; Sunday 18:00)."""

    def run(context: RunContext) -> str:
        today = context.started.astimezone(TZ).date()
        return brief_job.run_weekly(today, db=paths.personal_db, folder=paths.brief_dir)

    return run


def monthly_close_runner(paths: Paths) -> Runner:
    """Close last month from the restricted store and file it, root only (20.9; the 1st, 08:00)."""

    def run(context: RunContext) -> str:
        today = context.started.astimezone(TZ).date()
        return monthly_job.run_close(today, path=paths.restricted_db, folder=paths.monthly_dir)

    return run


def built_runners(
    paths: Paths, command: Command = run_command, gate: GateCall | None = None
) -> dict[str, Runner]:
    """Every runner in this release, by job id; ``gate`` feeds the daily brief."""
    return {
        "backup-check": backup_runner(paths, command),
        "pruning": prune_runner(paths),
        "restore-drill": drill_runner(paths, command),
        "daily-brief": daily_brief_runner(paths, gate),
        "weekly-review": weekly_review_runner(paths),
        "monthly-close": monthly_close_runner(paths),
    }
