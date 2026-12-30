"""Verify brief.extras only exposes rel, title, when, area, cls and no audit."""

from unittest.mock import patch

import pytest

from aiplatform.aivault.service import VaultService
from tests.aiplatform.test_aivault_service import BRAIN, TOOLS, vault  # noqa: F401


def _nudge_rows():
    """Synthetic nudges selector rows with surplus hidden fields."""
    return [
        {
            "rel": "nudge-public.md",
            "area": "empty",
            "title": "Public nudge",
            "when": "2028-01-28",
            "body": "hidden-public-body",
            "cls": "public",
            "next_action": "hidden-public-action",
        },
        {
            "rel": "nudge-health.md",
            "area": "health",
            "title": "Health nudge",
            "when": "2028-01-29",
            "body": "hidden-health-body",
            "cls": "internal",
            "next_action": "hidden-health-action",
        },
    ]


def _renewal_rows():
    """Synthetic renewals selector rows with surplus hidden fields."""
    return [
        {
            "rel": "renew-public.md",
            "area": "empty",
            "title": "Public renewal",
            "when": "2028-01-30",
            "body": "hidden-renew-public-body",
            "cls": "public",
            "next_action": "hidden-renew-action",
        },
        {
            "rel": "renew-health.md",
            "area": "health",
            "title": "Health renewal",
            "when": "2028-01-31",
            "body": "hidden-renew-health-body",
            "cls": "internal",
            "next_action": "hidden-renew-health-action",
        },
    ]


def test_brief_extras_field_boundary(vault: VaultService, monkeypatch: pytest.MonkeyPatch):  # noqa: F811
    """brief.extras exposes only rel, title, when, area, cls; no health row, no audit."""
    vault.brief_uid = 0
    audit_events: list[dict] = []
    vault.audit = lambda event: audit_events.append(event)

    with (
        patch("aiplatform.aivault.extras.nudges") as nudges,
        patch("aiplatform.aivault.extras.renewals") as renewals,
    ):
        nudges.return_value = _nudge_rows()
        renewals.return_value = _renewal_rows()
        answer = vault.handle(0, {"op": "brief.extras", "today": "2028-01-31"})

    assert answer["ok"], answer

    for extras in (answer["nudges"], answer["renewals"]):
        assert len(extras) == 2

        allowed_keys = {"rel", "title", "when", "area", "cls"}
        for entry in extras:
            assert set(entry.keys()) == allowed_keys, f"unexpected keys: {set(entry.keys())}"

        areas = {e["area"] for e in extras}
        assert "health" not in areas
        assert "empty" in areas

        cls_values = [e["cls"] for e in extras]
        assert cls_values == ["public", "internal"]

    assert audit_events == []

    assert nudges.call_count == 2
    assert renewals.call_count == 2
    for call in nudges.call_args_list:
        assert "health" in call.args[1]
    for call in renewals.call_args_list:
        assert "health" in call.args[1]
