---
id: c6b-brief-ops-tests
kind: tests
allowed_paths:
  - tests/aiplatform/test_operations_brief.py
checks:
  - python -m pytest -q tests/aiplatform/test_operations_brief.py
  - ruff check tests/aiplatform/test_operations_brief.py
  - ruff format --check tests/aiplatform/test_operations_brief.py
---
# Test the daily brief's scheduler job and socket operation

## Goal
Write `tests/aiplatform/test_operations_brief.py` for the `daily-brief` runner in
`src/aiplatform/operations/runners.py` and the `briefs.recent` operation in
`src/aiplatform/operations/service.py`. Do not change any source file.

## How to work
- Read only `daily_brief_runner` and `built_runners` in `runners.py`, and `BRAIN_OPS`,
  `handle`, `_read` and `_dispatch` in `service.py`. Do not read other files: the helpers below
  give you everything else.
- Write the file in two parts, running pytest after each.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
One-line module docstring naming spec 20.13. Plain test functions with `-> None` and one-line
docstrings; use pytest's `tmp_path`. Start the file with these helpers, verbatim:

```python
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from aiplatform.operations.lock import MaintenanceLock
from aiplatform.operations.runners import Paths, built_runners
from aiplatform.operations.schedule import load_schedule
from aiplatform.operations.scheduler import RunContext, Scheduler
from aiplatform.operations.service import BRAIN_OPS, OpsService
from aiplatform.operations.store import OpsStore
from aiplatform.personal.store import Records, migrate
from tests.aiplatform.conftest import RecordingAudit

CONFIG = Path(__file__).resolve().parents[2] / "config" / "schedule.yaml"
JOB = next(j for j in load_schedule(CONFIG) if j.id == "daily-brief")


def paths(tmp_path: Path) -> Paths:
    """Job paths with personal.db and the briefs folder under ``tmp_path``."""
    return Paths(
        audit_log=tmp_path / "a.jsonl",
        data_root=tmp_path,
        personal_db=tmp_path / "personal.db",
        brief_dir=tmp_path / "briefs",
    )


def run_at(tmp_path: Path, started: datetime) -> str:
    """Run the daily-brief job as the scheduler would, started at ``started``."""
    run = built_runners(paths(tmp_path))["daily-brief"]
    return run(RunContext(job=JOB, started=started, deadline=None))


def service(tmp_path: Path, callers: frozenset[int] | None = None) -> OpsService:
    """The scheduler's service, reading briefs from ``tmp_path / "briefs"``."""
    scheduler = Scheduler(
        load_schedule(CONFIG),
        OpsStore(":memory:"),
        {},
        MaintenanceLock(tmp_path / "m.lock"),
        RecordingAudit(),
    )
    return OpsService(
        scheduler=scheduler,
        rules=[],
        watchdog_status=tmp_path / "w.json",
        backup_status=tmp_path / "b.json",
        callers=callers if callers is not None else frozenset({os.getuid()}),
        brief_dir=tmp_path / "briefs",
    )


def add_due_case(db: Path) -> None:
    """Create ``db`` with principal Me and one case due 2026-12-05."""
    import sqlite3

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    migrate(conn)
    records = Records(conn)
    records.insert(
        "principals", {"id": "me", "display_name": "Me", "relationship": "self"}, actor="t"
    )
    records.insert(
        "cases",
        {
            "domain": "legal",
            "principal": "me",
            "status": "open",
            "title": "File the form",
            "due": "2026-12-05T00:00:00Z",
            "source": "owner",
            "created": "2026-11-01T00:00:00Z",
            "updated": "2026-11-01T00:00:00Z",
        },
        actor="t",
    )
    conn.commit()
    conn.close()
```

(Move the `import sqlite3` to the top of the file when ruff asks.)

Then these tests (about ten). The Owner's time zone is America/Los_Angeles (UTC-8 in December):

1. `"daily-brief"` is a key of `built_runners(paths(tmp_path))`.
2. Started `datetime(2026, 12, 5, 14, 15, tzinfo=UTC)` (06:15 local), the outcome is
   `"brief for 2026-12-05: Nothing due"` and `tmp_path / "briefs" / "daily-2026-12-05.json"`
   exists.
3. Started `datetime(2026, 12, 6, 7, 0, tzinfo=UTC)` (23:00 on Dec 5 local), the outcome names
   `2026-12-05`, not `2026-12-06`.
4. Started `datetime(2026, 12, 6, 8, 0, tzinfo=UTC)` (00:00 on Dec 6 local), it names `2026-12-06`.
5. With no `personal.db`, the run does not create `tmp_path / "personal.db"`.
6. With `add_due_case(tmp_path / "personal.db")`, the run started at
   `datetime(2026, 12, 5, 14, 15, tzinfo=UTC)` returns `"brief for 2026-12-05: 1 due"`, and the
   JSON file's `items` is `["Me · Due: File the form (2026-12-05)"]`.
7. `"briefs.recent"` is in `BRAIN_OPS`.
8. `service(tmp_path).handle(os.getuid(), {"op": "briefs.recent"})` with no briefs folder is
   `{"ok": True, "result": []}`.
9. After two runs (started Dec 5 and Dec 6 at 14:15 UTC), `briefs.recent` returns two results,
   newest first (`date` values `["2026-12-06", "2026-12-05"]`), each with `kind` `"daily"`.
10. A caller not in `callers` (`service(tmp_path, frozenset({os.getuid() + 1}))`) gets
    `{"ok": False, "error": "refused"}` for `briefs.recent`.

## Do not
Change any other file. No third-party imports besides pytest.

## Done when
Every command under `checks` passes.
