"""``brief.extras`` for the scheduler only: root gets reminders and warranty dates, no one else."""

from pathlib import Path

from aiplatform.aivault.service import VaultService
from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, vault  # noqa: F401


def _extras(service: VaultService, **kwargs) -> dict:
    """Call brief.extras with the given keyword args."""
    return service.handle(service.brief_uid, {"op": "brief.extras"} | kwargs)


def test_root_gets_empty_extras_when_no_notes(vault: VaultService):  # noqa: F811
    """Root with brief_uid set gets empty lists for nudges and renewals."""
    vault.brief_uid = 0
    result = _extras(vault, today="2026-12-30")
    assert result["ok"]
    assert result["nudges"] == []
    assert result["renewals"] == []


def test_brief_extras_structure(vault: VaultService):  # noqa: F811
    """The reply has ok, nudges and renewals keys."""
    vault.brief_uid = 0
    result = _extras(vault, today="2026-12-30")
    assert "ok" in result
    assert "nudges" in result
    assert "renewals" in result


def test_brain_tools_jobs_uid_get_extras_forbidden(vault: VaultService):  # noqa: F811
    """BRAIN, TOOLS and a jobs UID asking for brief.extras are forbidden."""
    vault.brief_uid = 0
    for uid in (BRAIN, TOOLS, 467):
        answer = vault.handle(uid, {"op": "brief.extras", "today": "2026-12-30"})
        assert answer["error"] == "forbidden"
    service = VaultService(vault.root, BRAIN, TOOLS, jobs_uid=467)
    assert (
        service.handle(467, {"op": "brief.extras", "today": "2026-12-30"})["error"] == "forbidden"
    )


def test_unknown_uid_gets_extras_forbidden(vault: VaultService):  # noqa: F811
    """A stranger asking for brief.extras gets forbidden."""
    vault.brief_uid = 0
    assert vault.handle(1234, {"op": "brief.extras", "today": "2026-12-30"})["error"] == "forbidden"


def test_brief_uid_none_makes_root_forbidden(tmp_path: Path):  # noqa: F811
    """With brief_uid None, root is forbidden on brief.extras."""
    service = VaultService(tmp_path, BRAIN, TOOLS)
    assert service.handle(0, {"op": "brief.extras", "today": "2026-12-30"})["error"] == "forbidden"


def test_brief_uid_collision_with_brain_gets_no_extras(vault: VaultService):  # noqa: F811
    """With brief_uid = BRAIN, Brain keeps its own ops and does not get brief.extras."""
    service = VaultService(vault.root, BRAIN, TOOLS, brief_uid=BRAIN)
    assert service.handle(BRAIN, {"op": "brain.areas"})["ok"]
    assert (
        service.handle(BRAIN, {"op": "brief.extras", "today": "2026-12-30"})["error"] == "forbidden"
    )


def test_missing_today_yields_bad_request(vault: VaultService):  # noqa: F811
    """Missing today field yields bad_request."""
    vault.brief_uid = 0
    result = _extras(vault)
    assert result["error"] == "bad_request"


def test_numeric_today_yields_bad_request(vault: VaultService):  # noqa: F811
    """A numeric today value yields bad_request."""
    vault.brief_uid = 0
    result = _extras(vault, today=20261230)
    assert result["error"] == "bad_request"


def test_bool_today_yields_bad_request(vault: VaultService):  # noqa: F811
    """A boolean today value yields bad_request."""
    vault.brief_uid = 0
    result = _extras(vault, today=True)
    assert result["error"] == "bad_request"


def test_invalid_month_yields_bad_request(vault: VaultService):  # noqa: F811
    """An invalid month in today yields bad_request."""
    vault.brief_uid = 0
    result = _extras(vault, today="2026-13-30")
    assert result["error"] == "bad_request"


def test_unexpected_timestamp_yields_bad_request(vault: VaultService):  # noqa: F811
    """A timestamp string instead of date yields bad_request."""
    vault.brief_uid = 0
    result = _extras(vault, today="2026-12-30T12:00:00")
    assert result["error"] == "bad_request"


def test_yesterday_yields_bad_request(vault: VaultService):  # noqa: F811
    """A relative word like yesterday yields bad_request."""
    vault.brief_uid = 0
    result = _extras(vault, today="yesterday")
    assert result["error"] == "bad_request"


def test_no_audit_payload_emitted(vault: VaultService):  # noqa: F811
    """brief.extras does not emit an audit payload."""
    vault.brief_uid = 0
    audit_events = []
    vault.audit = lambda event: audit_events.append(event)
    _extras(vault, today="2026-12-30")
    assert audit_events == []
