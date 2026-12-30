"""Verify renewal scope with real synthetic asset notes."""

from datetime import UTC, datetime
from pathlib import Path

from aiplatform.tool_server.identity import DataClass
from tests.aiplatform.test_aivault_service import _note, vault  # noqa: F401
from tests.aiplatform.test_bv1b_brief_op import _write


def test_visible_warranties_and_renewals(vault, tmp_path: Path):  # noqa: F811
    """Public and internal notes show; restricted stays hidden."""
    vault.brief_uid = 0

    stamp = int(datetime(2026, 12, 25, tzinfo=UTC).timestamp())

    # Public notes: one under projects, one under notes with health area
    _write(
        tmp_path,
        DataClass.PUBLIC,
        "projects/solar.md",
        _note("project", "side-projects", "Solar array"),
        stamp,
    )
    _write(
        tmp_path,
        DataClass.PUBLIC,
        "notes/sensors.md",
        _note("task", "health", "Sensor check"),
        stamp,
    )

    # Internal notes: one under projects, one under notes with health area
    _write(
        tmp_path,
        DataClass.INTERNAL,
        "projects/gate.md",
        _note("project", "home-yard", "Gate repair"),
        stamp,
    )
    _write(
        tmp_path,
        DataClass.INTERNAL,
        "notes/monitor.md",
        _note("task", "health", "Monitor data"),
        stamp,
    )

    # Restricted note with a distinct marker
    _write(
        tmp_path,
        DataClass.RESTRICTED,
        "projects/budget.md",
        _note("project", "finances", "Budget plan") + "\n# [restricted]\n",
        stamp,
    )

    # Asset note with warranty_end for renewal check
    _write(
        tmp_path,
        DataClass.INTERNAL,
        "projects/desk-lamp.md",
        _note("asset", "home-yard", "Desk lamp", status="active")
        + "\n- warranty_end: 2027-01-09\n",
        stamp,
    )

    vault.refresh()

    answer = vault.handle(0, {"op": "brief.extras", "today": "2026-12-30"})

    assert answer.get("ok") is True
    renewals = answer.get("renewals", [])

    # Check renewals dated 2027-01-09
    renewal_dates = {r["when"] for r in renewals}
    assert "2027-01-09" in renewal_dates

    # Assert visible entries are public then internal
    cls_order = [r["cls"] for r in renewals]
    public_renewals = [r for r in renewals if r["cls"] == "public"]
    internal_renewals = [r for r in renewals if r["cls"] == "internal"]
    assert cls_order == ["public"] * len(public_renewals) + ["internal"] * len(internal_renewals)

    # Check rel, when and cls correct
    for r in renewals:
        assert "rel" in r
        assert "when" in r
        assert "cls" in r
        assert r["when"] == "2027-01-09"

    # No marker for health, restricted or body
    for r in renewals:
        assert "marker" not in r
        assert r.get("area") != "health"
        assert r.get("cls") != "restricted"
