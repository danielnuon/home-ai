"""Tests for the frozen TriageReport dataclass in weekly_triage.

Verifies construction with nonzero counts, independence of instances,
FrozenInstanceError on mutation, and preservation of supplied fields.
"""

from dataclasses import FrozenInstanceError
from dataclasses import fields as dataclass_fields

import pytest

from aiplatform.jobs.weekly_triage import TriageReport


def _make_report(
    checked: int = 1,
    real: int = 2,
    doubted: int = 3,
    unread: int = 4,
    unsent: int = 5,
    requested: tuple[str, ...] | None = None,
    triaged: dict[str, str] | None = None,
) -> TriageReport:
    """Build a TriageReport with the given parameters."""
    if requested is None and triaged is None:
        return TriageReport(
            checked=checked,
            real=real,
            doubted=doubted,
            unread=unread,
            unsent=unsent,
        )
    return TriageReport(
        checked=checked,
        real=real,
        doubted=doubted,
        unread=unread,
        unsent=unsent,
        requested=requested if requested is not None else tuple(),
        triaged=dict(triaged) if triaged is not None else {},
    )


# ---------------------------------------------------------------------------
# Core construction and count assertions
# ---------------------------------------------------------------------------


def test_counts_are_set() -> None:
    """Report fields reflect the supplied integer counts exactly."""
    report = _make_report(checked=7, real=11, doubted=13, unread=17, unsent=19)
    assert report.checked == 7
    assert report.real == 11
    assert report.doubted == 13
    assert report.unread == 17
    assert report.unsent == 19


def test_default_requested_is_empty_tuple() -> None:
    """When not supplied, requested is an empty tuple."""
    report = _make_report()
    assert report.requested == ()


def test_default_triaged_is_empty_dict() -> None:
    """When not supplied, triaged is an empty dict."""
    report = _make_report()
    assert report.triaged == {}


# ---------------------------------------------------------------------------
# Independence: mutate one triaged dict, confirm the other is untouched
# ---------------------------------------------------------------------------


def test_mutating_one_triaged_does_not_affect_other() -> None:
    """Mutating triaged on one instance leaves the other empty."""
    a = _make_report()
    b = _make_report()
    a.triaged["key1"] = "value1"
    assert a.triaged == {"key1": "value1"}
    assert b.triaged == {}


def test_triaged_independence_with_values() -> None:
    """Both instances carry distinct triaged dicts independently."""
    a = _make_report(triaged={"x": "1"})
    b = _make_report(triaged={"y": "2"})
    a.triaged["z"] = "3"
    assert a.triaged == {"x": "1", "z": "3"}
    assert b.triaged == {"y": "2"}


# ---------------------------------------------------------------------------
# FrozenInstanceError on assignment
# ---------------------------------------------------------------------------


def test_frozen_instance_error_on_checked_assignment() -> None:
    """Assigning to checked raises FrozenInstanceError."""
    report = _make_report()
    with pytest.raises(FrozenInstanceError):
        report.checked = 99


def test_frozen_instance_error_on_real_assignment() -> None:
    """Assigning to real raises FrozenInstanceError."""
    report = _make_report()
    with pytest.raises(FrozenInstanceError):
        report.real = 99


def test_frozen_instance_error_on_doubted_assignment() -> None:
    """Assigning to doubted raises FrozenInstanceError."""
    report = _make_report()
    with pytest.raises(FrozenInstanceError):
        report.doubted = 99


def test_frozen_instance_error_on_unread_assignment() -> None:
    """Assigning to unread raises FrozenInstanceError."""
    report = _make_report()
    with pytest.raises(FrozenInstanceError):
        report.unread = 99


def test_frozen_instance_error_on_unsent_assignment() -> None:
    """Assigning to unsent raises FrozenInstanceError."""
    report = _make_report()
    with pytest.raises(FrozenInstanceError):
        report.unsent = 99


# ---------------------------------------------------------------------------
# Supplied request tuple and date map preservation
# ---------------------------------------------------------------------------


def test_supplied_request_tuple_preserved() -> None:
    """A real supplied request tuple is kept verbatim."""
    req = ("user@example.com", "admin@example.com")
    report = _make_report(requested=req)
    assert report.requested == req


def test_supplied_triaged_dict_preserved() -> None:
    """A real supplied triaged dict is kept verbatim."""
    triaged = {"2024-01-15": "reviewed", "2024-02-20": "approved"}
    report = _make_report(triaged=triaged)
    assert report.triaged == triaged


def test_request_tuple_not_mutated_by_another_instance() -> None:
    """Request tuples on separate instances remain independent."""
    req_a = ("a@x.com",)
    req_b = ("b@x.com",)
    report_a = _make_report(requested=req_a)
    report_b = _make_report(requested=req_b)
    assert report_a.requested == ("a@x.com",)
    assert report_b.requested == ("b@x.com",)


# ---------------------------------------------------------------------------
# Property reference: verify all dataclass fields are present
# ---------------------------------------------------------------------------


def test_all_expected_fields_present() -> None:
    """The dataclass exposes exactly the five count fields plus two optional."""
    field_names = {f.name for f in dataclass_fields(TriageReport)}
    expected = {"checked", "real", "doubted", "unread", "unsent", "requested", "triaged"}
    assert field_names == expected


def test_frozen_dataclass_attribute() -> None:
    """TriageReport is a frozen dataclass."""
    assert TriageReport.__dataclass_params__.frozen is True
    report = _make_report()
    with pytest.raises(FrozenInstanceError):
        report.checked = 0
