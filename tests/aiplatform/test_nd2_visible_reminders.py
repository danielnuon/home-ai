"""Verify reminder scope with real synthetic task notes."""

from datetime import UTC, datetime
from pathlib import Path

from aiplatform.tool_server.identity import DataClass
from tests.aiplatform.test_aivault_service import _note, vault  # noqa: F401
from tests.aiplatform.test_bv1b_brief_op import _write


def test_visible_reminders_scope(vault, tmp_path: Path):  # noqa: F811
    """Public and internal visible notes show; restricted stays out."""
    vault.brief_uid = 0

    stamp = int(datetime(2026, 12, 25, tzinfo=UTC).timestamp())

    # Write visible notes for PUBLIC and INTERNAL under projects and health area
    _write(
        tmp_path,
        DataClass.PUBLIC,
        "projects/site.md",
        _note("task", "home-yard", "Public task", status="active", next_action="Read"),
        stamp,
    )
    _write(
        tmp_path,
        DataClass.PUBLIC,
        "projects/health.md",
        _note("task", "health", "Health task", status="active", next_action="Read"),
        stamp,
    )
    _write(
        tmp_path,
        DataClass.INTERNAL,
        "projects/roof.md",
        _note("task", "home-yard", "Internal task", status="active", next_action="Read"),
        stamp,
    )
    _write(
        tmp_path,
        DataClass.INTERNAL,
        "projects/checkup.md",
        _note("task", "health", "Checkup task", status="active", next_action="Read"),
        stamp,
    )

    # Add a separate restricted note with a distinct marker
    _write(
        tmp_path,
        DataClass.RESTRICTED,
        "projects/secrets.md",
        _note(
            "task",
            "finances",
            "Restricted task",
            status="active",
            next_action="Read",
            marker="secret",
        ),
        stamp,
    )

    vault.refresh()
    answer = vault.handle(0, {"op": "brief.extras", "today": "2026-12-30"})

    assert answer["ok"]
    nudges = answer["nudges"]

    # Check nudges dated 2026-12-25
    for n in nudges:
        assert n["when"] == "2026-12-25"

    # Visible entries are public then internal, rel, when and cls correct
    cls_list = [n["cls"] for n in nudges]
    assert cls_list == ["public", "internal"]

    rel_list = [n["rel"] for n in nudges]
    assert rel_list == ["projects/site.md", "projects/roof.md"]

    title_list = [n["title"] for n in nudges]
    assert title_list == ["Public task", "Internal task"]

    for n in nudges:
        assert set(n.keys()) == {"rel", "title", "area", "when", "cls"}

    # No marker for health, restricted or body
    for n in nudges:
        assert "marker" not in n
        assert "body" not in n
