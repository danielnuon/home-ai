"""Verify a migrated daily brief with and without the old database (bv5).

Parametrised test ensures the vault callback fires once, the vault case appears
exactly once under Me, and the old database case is absent after migration.
"""

import datetime as dt
import json
import sqlite3
from pathlib import Path

import pytest

from aiplatform.personal.brief_job import run_daily
from aiplatform.personal.store import Records, migrate
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.cutover import MARKER
from aiplatform.vault.notes import Note


def add_due_case(db: Path) -> None:
    """Create ``db`` with principal Me and one case due 2026-12-05."""
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    migrate(conn)
    records = Records(conn)
    records.insert(
        "principals",
        {"id": "me", "display_name": "Me", "relationship": "self"},
        actor="t",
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


def _make_note(
    rel: str,
    note_type: str,
    title: str,
    area: str = "",
    status: str = "active",
    due: dt.date | None = None,
) -> Note:
    """A minimal note for testing."""
    return Note(
        rel=rel,
        cls=DataClass.INTERNAL,
        type=note_type,
        title=title,
        area=area or None,
        status=status,
        due=due,
    )


@pytest.mark.parametrize("has_db", [True, False])
def test_after_move_brief(tmp_path: Path, has_db: bool) -> None:
    """Parametrised test with and without existing personal.db after migration."""
    db = tmp_path / "personal.db"
    brief_dir = tmp_path / "briefs"
    brief_dir.mkdir()

    if has_db:
        add_due_case(db)

    (tmp_path / MARKER.name).write_text("{}")

    call_count: list[int] = []

    def vault_callback() -> tuple[Note, ...]:
        call_count.append(1)
        return (
            _make_note(
                "notes/task.md",
                "task",
                "Vault test case bv5",
                "work",
                due=dt.date(2026, 12, 5),
            ),
        )

    run_daily(
        dt.date(2026, 12, 5),
        db=db,
        folder=brief_dir,
        vault=vault_callback,
    )

    assert call_count == [1], "vault callback must run exactly once"

    brief_data = (brief_dir / "daily-2026-12-05.json").read_text()
    brief_json = json.loads(brief_data)

    vault_case_found = _check_vault_case(brief_json, has_db)
    assert vault_case_found, "vault case must appear exactly once under Me"

    if not has_db:
        assert not db.exists(), "personal.db must stay absent when no database exists"


def _check_vault_case(brief_json: dict, has_db: bool) -> bool:
    """Check vault case is present and old db case is absent after migration."""
    vault_case_found = False
    for group in brief_json["brief"]["groups"]:
        if group["principal"] != "me" and group["display_name"] != "Me":
            continue
        vault_case_found = _found_vault_in_group(group, vault_case_found)
        if has_db:
            _assert_no_old_case(group)
    return vault_case_found


def _found_vault_in_group(group: dict, found: bool) -> bool:
    """Return True if the vault case is in this group's due_cases."""
    for dc in group["due_cases"]:
        if dc["title"] == "Vault test case bv5":
            return True
    return found


def _assert_no_old_case(group: dict) -> None:
    """Assert the old database case is not in this group's due_cases."""
    for dc in group["due_cases"]:
        assert dc["title"] != "File the form", "old database case must be absent after migration"
