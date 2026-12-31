"""Test the visible warning after the vault becomes unavailable (bv5)."""

import datetime as dt
import json
import sqlite3
from pathlib import Path

from aiplatform.personal import brief_job, vault_source
from aiplatform.personal.brief import Brief, Group, Item
from aiplatform.vault import cutover


def _make_note(
    rel: str,
    note_type: str,
    title: str,
    area: str = "",
    status: str = "active",
    due: dt.date | None = None,
) -> vault_source.Note:
    """A minimal note for testing."""
    return vault_source.Note(
        rel=rel,
        cls=vault_source.DataClass.INTERNAL,
        type=note_type,
        title=title,
        area=area or None,
        status=status,
        due=due,
    )


def _brief(
    groups: tuple[Group, ...] = (),
    approvals: tuple[Item, ...] = (),
    away: bool = False,
    date_str: str = "2026-02-01",
) -> Brief:
    """A minimal brief."""
    return Brief(
        date=date_str,
        away=away,
        groups=groups,
        approvals=approvals,
    )


def add_due_case(db: Path) -> None:
    """Create ``db`` with principal Me and one case due 2026-12-05."""
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    brief_job.migrate(conn)
    records = brief_job.Records(conn)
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


def test_vault_outage_after_migration(tmp_path: Path) -> None:
    """Vault returns None after migration: VAULT_DOWN in approvals, no old case."""
    today = dt.date(2026, 12, 5)
    db = tmp_path / "personal.db"
    folder = tmp_path / "briefs"
    marker_path = tmp_path / cutover.MARKER.name

    # Set up: create personal.db with a case and write the migration marker
    add_due_case(db)
    marker_path.write_text("{}")

    # Run with a vault callback that returns None (vault outage)
    outcome = brief_job.run_daily(
        today,
        db=db,
        folder=folder,
        sources=None,
        vault=lambda: None,
    )

    # The brief was written successfully
    assert "brief for 2026-12-05" in outcome

    # Read the stored JSON
    brief_file = folder / "daily-2026-12-05.json"
    data = json.loads(brief_file.read_text())
    brief = data["brief"]

    # approvals must include the VAULT_DOWN line whose ref is "vault"
    approval_refs = [a["ref"] for a in brief["approvals"]]
    assert "vault" in approval_refs

    # The old case from personal.db must NOT appear anywhere in the brief
    # (after migration, cases come from vault, and vault returned None)
    all_titles = set()
    for group in brief.get("groups", []):
        for section in ("due_cases", "obligations", "bills", "nudges", "agenda", "threads"):
            for item in group.get(section, []):
                all_titles.add(item["title"])
    assert "File the form" not in all_titles
