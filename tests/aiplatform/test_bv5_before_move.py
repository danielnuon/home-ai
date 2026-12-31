"""Tests for brief_job before the vault move: daily and weekly use personal.db directly.

Before cutover the vault callback must never be invoked; after patching
cutover.moved to raise, the exception must propagate and no report is written.
"""

import datetime as dt
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from aiplatform.personal import brief_job
from tests.aiplatform.test_operations_brief import add_due_case


def test_run_daily_before_move_uses_db(tmp_path: Path) -> None:
    """run_daily writes a brief from personal.db when the vault callback raises."""
    db = tmp_path / "personal.db"
    folder = tmp_path / "briefs"
    add_due_case(db)

    def vault_callback() -> None:
        raise AssertionError("vault should not be called before move")

    today = dt.date(2026, 12, 5)
    outcome = brief_job.run_daily(
        today,
        db=db,
        folder=folder,
        vault=vault_callback,
    )

    assert "brief for 2026-12-05" in outcome
    json_path = folder / "daily-2026-12-05.json"
    assert json_path.exists()
    data = json.loads(json_path.read_text())
    assert data["kind"] == "daily"
    brief = data["brief"]
    due_titles = [item["title"] for group in brief["groups"] for item in group["due_cases"]]
    assert "File the form" in due_titles


def test_run_weekly_before_move_uses_db(tmp_path: Path) -> None:
    """run_weekly writes a review from personal.db when the vault callback raises."""
    db = tmp_path / "personal.db"
    folder = tmp_path / "briefs"
    add_due_case(db)

    def vault_callback() -> None:
        raise AssertionError("vault should not be called before move")

    today = dt.date(2026, 12, 5)
    outcome = brief_job.run_weekly(
        today,
        db=db,
        folder=folder,
        vault=vault_callback,
    )

    assert "weekly review for 2026-12-05" in outcome
    json_path = folder / "weekly-2026-12-05.json"
    assert json_path.exists()
    data = json.loads(json_path.read_text())
    assert data["kind"] == "weekly"
    review = data["review"]
    stale_titles = [item["title"] for item in review["stale_cases"]]
    assert "File the form" in stale_titles


def test_run_daily_cutover_error(tmp_path: Path) -> None:
    """A sentinel OSError from cutover.moved propagates and no report is written."""
    db = tmp_path / "personal.db"
    folder = tmp_path / "briefs"
    add_due_case(db)

    sentinel = OSError("cutover error")

    with patch.object(brief_job.cutover, "moved", side_effect=sentinel):
        today = dt.date(2026, 12, 5)
        with pytest.raises(OSError, match="cutover error"):
            brief_job.run_daily(today, db=db, folder=folder)

    assert not (folder / "daily-2026-12-05.json").exists()


def test_run_weekly_cutover_error(tmp_path: Path) -> None:
    """A sentinel OSError from cutover.moved propagates and no report is written."""
    db = tmp_path / "personal.db"
    folder = tmp_path / "briefs"
    add_due_case(db)

    sentinel = OSError("cutover error")

    with patch.object(brief_job.cutover, "moved", side_effect=sentinel):
        today = dt.date(2026, 12, 5)
        with pytest.raises(OSError, match="cutover error"):
            brief_job.run_weekly(today, db=db, folder=folder)

    assert not (folder / "weekly-2026-12-05.json").exists()
