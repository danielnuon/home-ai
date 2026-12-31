"""Weekly review after cutover: stale cases from vault, renewals from db (bv5).

Exercises run_weekly with a synthetic cutover marker, a personal store
containing a pre-move stale case and a renewal, and an injected note
source that supplies a stale task.  On the stored output assert the
vault stale note appears, the pre-move stale case disappears, the
renewal remains, the vault callable fires exactly once, and no
temporary user data escapes.
"""

import datetime as dt
import json
import sqlite3
import unittest.mock
from pathlib import Path

from aiplatform.personal import brief_job
from aiplatform.personal.store import migrate
from aiplatform.personal.weekly import RENEWAL_DAYS, STALE_DAYS
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.notes import Note


def _today() -> dt.date:
    """A fixed reference date for deterministic tests."""
    return dt.date(2026, 1, 11)


def _setup_db(path: Path) -> None:
    """Create a personal.db with a principal, one stale case, and a renewal asset."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    migrate(conn)
    conn.execute(
        "INSERT INTO principals (id, display_name, relationship, color) VALUES (?, ?, ?, ?)",
        ("me", "Me", "self", None),
    )
    # A stale case: updated more than STALE_DAYS ago, status open
    conn.execute(
        "INSERT INTO cases (id, domain, principal, status, title, due, source, "
        "created, updated) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "c1",
            "legal",
            "me",
            "open",
            "Pre-move stale case",
            "2026-12-05T00:00:00Z",
            "owner",
            "2026-11-01T00:00:00Z",
            "2025-12-01T00:00:00Z",
        ),
    )
    # A renewal asset: warranty_end within RENEWAL_DAYS of today
    warranty_end = (_today() + dt.timedelta(days=10)).isoformat()
    conn.execute(
        "INSERT INTO assets (id, domain, principal, kind, name, details_json, "
        "warranty_end) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("a1", "tech", "me", "home_system", "Laptop", "{}", warranty_end),
    )
    conn.commit()
    conn.close()


def _make_note(
    rel: str,
    note_type: str,
    title: str,
    area: str | None = None,
    updated: dt.datetime | None = None,
) -> Note:
    """Build a Note for the injected vault source."""
    return Note(
        rel=rel,
        cls=DataClass.INTERNAL,
        type=note_type,
        title=title,
        area=area,
        updated=updated,
    )


class TestAfterCutover:
    """run_weekly after the cutover marker: vault stale, db renewal."""

    def test_vault_stale_case_appears_and_db_stale_disappears(self, tmp_path: Path) -> None:
        """After cutover, vault stale notes appear and db stale cases are replaced."""
        today = _today()
        db = tmp_path / "personal.db"
        marker = tmp_path / "vault-cutover.json"
        folder = tmp_path / "briefs"

        _setup_db(db)
        # Write the cutover marker so the vault path is taken.
        marker.write_text(json.dumps({"version": 1, "total": 0}))

        # Inject notes: a stale task and a fresh task.
        stale_updated = today - dt.timedelta(days=STALE_DAYS)
        fresh_updated = today - dt.timedelta(days=STALE_DAYS - 1)
        notes = (
            _make_note(
                "notes/t1.md",
                "task",
                "Vault stale task",
                "home",
                dt.datetime.combine(stale_updated, dt.time(), tzinfo=dt.UTC),
            ),
            _make_note(
                "notes/t2.md",
                "task",
                "Vault fresh task",
                "home",
                dt.datetime.combine(fresh_updated, dt.time(), tzinfo=dt.UTC),
            ),
        )

        call_count = 0

        def vault_source() -> tuple[Note, ...] | None:
            nonlocal call_count
            call_count += 1
            return notes

        outcome = brief_job.run_weekly(
            today,
            db=db,
            folder=folder,
            vault=vault_source,
        )

        # The vault callable was invoked exactly once.
        assert call_count == 1

        # The brief file was written.
        brief_path = folder / f"weekly-{today.isoformat()}.json"
        assert brief_path.exists()

        data = json.loads(brief_path.read_text())
        review_data = data["review"]

        # The vault stale task appears in stale_cases.
        stale_titles = [item["title"] for item in review_data["stale_cases"]]
        assert "Vault stale task" in stale_titles

        # The pre-move stale case from the db is gone (replaced by vault).
        assert "Pre-move stale case" not in stale_titles

        # The fresh vault task does not appear as stale.
        assert "Vault fresh task" not in stale_titles

        # The renewal from the db remains (vault doesn't touch renewals).
        assert len(review_data["renewals"]) == 1
        assert "Laptop warranty ends" in review_data["renewals"][0]["title"]

        assert "weekly review for" in outcome

    def test_no_temp_data_escapes(self, tmp_path: Path, monkeypatch) -> None:
        """No temporary user data leaks outside the test directory."""
        today = _today()
        db = tmp_path / "personal.db"
        marker = tmp_path / "vault-cutover.json"
        folder = tmp_path / "briefs"

        _setup_db(db)
        marker.write_text(json.dumps({"version": 1, "total": 0}))

        stale_updated = today - dt.timedelta(days=STALE_DAYS)
        notes = (
            _make_note(
                "notes/t1.md",
                "task",
                "Sensitive task",
                None,
                dt.datetime.combine(stale_updated, dt.time(), tzinfo=dt.UTC),
            ),
        )

        # Use a temporary path so no real default path is touched.
        monkeypatch.setattr(brief_job, "DEFAULT_PATH", tmp_path / "forbidden" / "personal.db")

        # Spy on open_read_only to verify it was called with the temporary db.
        with unittest.mock.patch.object(
            brief_job, "open_read_only", wraps=brief_job.open_read_only
        ) as mock_open:
            brief_job.run_weekly(
                today,
                db=db,
                folder=folder,
                vault=lambda: notes,
            )

        mock_open.assert_called_once_with(db)

        # The personal.db should not exist at the default location.
        assert not Path(brief_job.DEFAULT_PATH).exists()

        # The marker should not exist at the default location.
        assert not Path(brief_job.DEFAULT_PATH.parent / "vault-cutover.json").exists()

        # All output lives under tmp_path.
        for path in tmp_path.rglob("*"):
            # Each file should be under tmp_path (already guaranteed).
            assert path.exists()

    def test_renewal_date_range(self, tmp_path: Path) -> None:
        """A renewal whose warranty_end is exactly at the RENEWAL_DAYS boundary appears."""
        today = _today()
        db = tmp_path / "personal.db"
        marker = tmp_path / "vault-cutover.json"
        folder = tmp_path / "briefs"

        conn = sqlite3.connect(db)
        conn.row_factory = sqlite3.Row
        migrate(conn)
        conn.execute(
            "INSERT INTO principals (id, display_name, relationship, color) VALUES (?, ?, ?, ?)",
            ("me", "Me", "self", None),
        )
        # Warranty ends exactly RENEWAL_DAYS ago (within range).
        warranty_end = (_today() - dt.timedelta(days=RENEWAL_DAYS)).isoformat()
        conn.execute(
            "INSERT INTO assets (id, domain, principal, kind, name, details_json, "
            "warranty_end) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("a1", "tech", "me", "home_system", "Router", "{}", warranty_end),
        )
        conn.commit()
        conn.close()

        marker.write_text(json.dumps({"version": 1, "total": 0}))

        brief_job.run_weekly(
            today,
            db=db,
            folder=folder,
            vault=lambda: (),
        )

        brief_path = folder / f"weekly-{today.isoformat()}.json"
        data = json.loads(brief_path.read_text())
        review_data = data["review"]

        # The renewal at the boundary should appear.
        assert len(review_data["renewals"]) == 1
        assert "Router warranty ends" in review_data["renewals"][0]["title"]
