"""Tests for the weekly review job and its runner (spec 20.13)."""

import json
import os
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

from aiplatform.operations.runners import Paths, built_runners
from aiplatform.operations.schedule import load_schedule
from aiplatform.operations.scheduler import RunContext
from aiplatform.personal.brief_job import recent, run_weekly
from aiplatform.personal.store import migrate

CONFIG = Path(__file__).resolve().parents[2] / "config" / "schedule.yaml"
JOB = next(j for j in load_schedule(CONFIG) if j.id == "weekly-review")


def _make_db(tmp_path: Path) -> Path:
    """Create a personal.db with one principal under ``tmp_path``."""
    db = tmp_path / "personal.db"
    conn = sqlite3.connect(db)
    migrate(conn)
    conn.execute(
        "INSERT INTO principals VALUES ('me', 'Me', 'self', NULL)",
    )
    conn.commit()
    conn.close()
    return db


def test_run_weekly_writes_files(tmp_path: Path) -> None:
    """run_weekly writes weekly-2026-12-13.json and .md with correct JSON fields."""
    db = _make_db(tmp_path)
    folder = tmp_path / "briefs"
    text = run_weekly(date(2026, 12, 13), db=db, folder=folder)
    json_path = folder / "weekly-2026-12-13.json"
    md_path = folder / "weekly-2026-12-13.md"
    assert json_path.exists()
    assert md_path.exists()
    data = json.loads(json_path.read_text())
    assert data["kind"] == "weekly"
    assert data["id"] == "weekly-2026-12-13"
    expected_summary = text.split("weekly review for 2026-12-13: ")[1]
    assert data["summary"] == expected_summary


def test_run_weekly_file_permissions(tmp_path: Path) -> None:
    """Both JSON and Markdown files have mode 0o640."""
    db = _make_db(tmp_path)
    folder = tmp_path / "briefs"
    run_weekly(date(2026, 12, 13), db=db, folder=folder)
    for suffix in (".json", ".md"):
        p = folder / f"weekly-2026-12-13{suffix}"
        assert os.stat(p).st_mode & 0o777 == 0o640


def test_run_weekly_markdown_header(tmp_path: Path) -> None:
    r"""The Markdown starts with '# Weekly review, 2026-12-13\n'."""
    db = _make_db(tmp_path)
    folder = tmp_path / "briefs"
    run_weekly(date(2026, 12, 13), db=db, folder=folder)
    md_path = folder / "weekly-2026-12-13.md"
    text = md_path.read_text()
    assert text.startswith("# Weekly review, 2026-12-13\n")


def test_run_weekly_missing_db(tmp_path: Path) -> None:
    """A missing personal.db still writes a review with every section empty."""
    db = tmp_path / "personal.db"
    assert not db.exists()
    folder = tmp_path / "briefs"
    text = run_weekly(date(2026, 12, 13), db=db, folder=folder)
    assert not db.exists()
    assert "0 stale cases, 0 renewals, 0 leads, 0 rules to confirm" in text


def test_run_weekly_stale_case(tmp_path: Path) -> None:
    """An open case updated 20 days earlier shows up as 1 stale case."""
    db = _make_db(tmp_path)
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO cases (id, domain, principal, title, status, source, created, updated) "
        "VALUES ('c1', 'legal', 'me', 'Old case', 'open', 'owner', "
        "'2026-11-23T09:00:00Z', '2026-11-23T09:00:00Z')",
    )
    conn.commit()
    conn.close()
    folder = tmp_path / "briefs"
    text = run_weekly(date(2026, 12, 13), db=db, folder=folder)
    assert text.startswith("weekly review for 2026-12-13: 1 stale case")


def test_recent_order(tmp_path: Path) -> None:
    """Recent returns the daily first, then the weekly (newest date first)."""
    folder = tmp_path / "briefs"
    folder.mkdir()
    (folder / "daily-2026-12-14.json").write_text(
        json.dumps(
            {
                "id": "daily-2026-12-14",
                "kind": "daily",
                "date": "2026-12-14",
                "summary": "s",
                "items": [],
            }
        ),
    )
    (folder / "weekly-2026-12-13.json").write_text(
        json.dumps(
            {
                "id": "weekly-2026-12-13",
                "kind": "weekly",
                "date": "2026-12-13",
                "summary": "s",
                "items": [],
            }
        ),
    )
    items = recent(folder)
    assert len(items) == 2
    assert items[0]["id"] == "daily-2026-12-14"
    assert items[1]["id"] == "weekly-2026-12-13"


def test_weekly_review_runner(tmp_path: Path) -> None:
    """built_runners weekly-review runner returns text containing the review date."""
    db = _make_db(tmp_path)
    paths = Paths(
        audit_log=tmp_path / "a.jsonl",
        data_root=tmp_path,
        personal_db=db,
        brief_dir=tmp_path / "briefs",
    )
    run = built_runners(paths)["weekly-review"]
    started = datetime(2026, 12, 14, 2, 0, tzinfo=UTC)
    text = run(RunContext(job=JOB, started=started, deadline=None))
    assert "2026-12-13" in text
