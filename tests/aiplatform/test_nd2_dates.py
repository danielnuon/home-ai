"""Tests for ``brief.extras`` date validation in the vault service.

Refuses malformed and non-canonical ``today`` inputs without leaking them,
using the ``vault`` fixture and ``brief_uid=0``.
"""

from aiplatform.aivault.service import VaultService
from tests.aiplatform.test_aivault_service import BRAIN, TOOLS, vault  # noqa: F401


def _extras(vault: VaultService, today: object) -> dict:  # noqa: F811,ARG001
    """Call brief.extras with the given today value."""
    return vault.handle(0, {"op": "brief.extras", "today": today})


def test_valid_canonical_today_returns_ok(vault: VaultService):  # noqa: F811
    """A genuine canonical day like 2028-02-29 is accepted."""
    vault.brief_uid = 0
    answer = _extras(vault, "2028-02-29")
    assert answer["ok"]


def test_invalid_date_leaks_no_input(vault: VaultService):  # noqa: F811
    """Invalid dates return bad_request without echoing the input."""
    vault.brief_uid = 0
    for bad in ("2027-02-29", "2027-02-30", "not-a-date"):
        answer = _extras(vault, bad)
        assert answer["error"] == "bad_request"
        assert bad not in answer.get("message", "")


def test_integer_today_is_rejected(vault: VaultService):  # noqa: F811
    """An integer today is bad_request."""
    vault.brief_uid = 0
    answer = _extras(vault, 12345)
    assert answer["error"] == "bad_request"


def test_boolean_today_is_rejected(vault: VaultService):  # noqa: F811
    """A boolean today is bad_request."""
    vault.brief_uid = 0
    answer = _extras(vault, True)
    assert answer["error"] == "bad_request"


def test_missing_today_is_rejected(vault: VaultService):  # noqa: F811
    """No today field is bad_request."""
    vault.brief_uid = 0
    answer = vault.handle(0, {"op": "brief.extras"})
    assert answer["error"] == "bad_request"


def test_compact_date_is_rejected(vault: VaultService):  # noqa: F811
    """Compact date 20261230 is bad_request."""
    vault.brief_uid = 0
    answer = _extras(vault, "20261230")
    assert answer["error"] == "bad_request"


def test_iso_week_date_is_rejected(vault: VaultService):  # noqa: F811
    """ISO week date 2026-W01-1 is bad_request."""
    vault.brief_uid = 0
    answer = _extras(vault, "2026-W01-1")
    assert answer["error"] == "bad_request"


def test_whitespace_today_is_rejected(vault: VaultService):  # noqa: F811
    """Whitespace-only today is bad_request."""
    vault.brief_uid = 0
    answer = _extras(vault, "   ")
    assert answer["error"] == "bad_request"


def test_full_timestamp_is_rejected(vault: VaultService):  # noqa: F811
    """Full timestamp 2026-12-30T10:00:00 is bad_request."""
    vault.brief_uid = 0
    answer = _extras(vault, "2026-12-30T10:00:00")
    assert answer["error"] == "bad_request"


def test_path_like_text_is_rejected(vault: VaultService):  # noqa: F811
    """Path-like text is bad_request."""
    vault.brief_uid = 0
    answer = _extras(vault, "/etc/passwd")
    assert answer["error"] == "bad_request"


def test_date_min_overflows_renewal_window(vault: VaultService):  # noqa: F811
    """date.min would overflow a +/-renewal window."""
    vault.brief_uid = 0
    answer = _extras(vault, "0001-01-01")
    assert answer["error"] == "bad_request"


def test_date_max_overflows_renewal_window(vault: VaultService):  # noqa: F811
    """date.max would overflow a +/-renewal window."""
    vault.brief_uid = 0
    answer = _extras(vault, "9999-12-31")
    assert answer["error"] == "bad_request"


def test_no_audit_on_valid_empty_result(vault: VaultService):  # noqa: F811
    """Valid empty result does not produce an audit line."""
    vault.brief_uid = 0
    events = []
    vault.audit = events.append
    answer = _extras(vault, "2028-02-29")
    assert answer["ok"]
    assert events == []


def test_no_audit_on_refusals(vault: VaultService):  # noqa: F811
    """Refusals do not produce an audit line."""
    vault.brief_uid = 0
    events = []
    vault.audit = events.append
    answer = _extras(vault, "not-a-date")
    assert answer["error"] == "bad_request"
    assert events == []


def test_non_brief_uid_forbidden(vault: VaultService):  # noqa: F811
    """Non-brief uid gets forbidden."""
    vault.brief_uid = 0
    answer = vault.handle(BRAIN, {"op": "brief.extras", "today": "2028-02-29"})
    assert answer["error"] == "forbidden"


def test_tools_uid_forbidden(vault: VaultService):  # noqa: F811
    """TOOLS uid gets forbidden for brief.extras."""
    vault.brief_uid = 0
    answer = vault.handle(TOOLS, {"op": "brief.extras", "today": "2028-02-29"})
    assert answer["error"] == "forbidden"
