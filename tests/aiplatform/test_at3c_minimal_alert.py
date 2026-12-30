"""Minimal alert edge cases: one-char ids, exact length boundaries, and malformed siblings.

Tests that read_rows accepts one-character alphanumeric ids with single printable titles
(including non-ASCII letters), exact 80-char titles and 400-char details, empty details,
and rejects over-length titles (81), empty titles, over-length details (401), and ids
of length 81. Malformed rows must not poison valid siblings.
"""

import datetime as dt
from typing import Any

from control_center.backends.queue_alerts import read_rows

NOW = dt.datetime(2026, 1, 5, 12, tzinfo=dt.UTC)


def _row(alert_id: str = "a", **changes: Any) -> dict[str, Any]:
    """A minimal valid row."""
    return {
        "id": alert_id,
        "title": "T",
        "detail": "",
        "since": "2026-01-05T09:00:00+00:00",
        "page": "jobs",
    } | changes


def test_one_char_alphanumeric_id_accepted() -> None:
    """A one-character alphanumeric id is accepted."""
    row = _row(alert_id="x")
    assert [alert.id for alert in read_rows({"attention": [row]})] == ["x"]


def test_one_char_id_with_non_ascii_title_accepted() -> None:
    """A one-char id with a single non-ASCII printable letter is accepted."""
    row = _row(alert_id="x", title="é")
    assert [alert.id for alert in read_rows({"attention": [row]})] == ["x"]
    assert read_rows({"attention": [row]})[0].title == "é"


def test_empty_detail_accepted() -> None:
    """An empty detail is valid."""
    row = _row(alert_id="a", detail="")
    alerts = read_rows({"attention": [row]})
    assert len(alerts) == 1
    assert alerts[0].detail == ""


def test_title_exactly_80_accepted() -> None:
    """A title of exactly 80 characters is accepted."""
    row = _row(alert_id="a", title="t" * 80)
    alerts = read_rows({"attention": [row]})
    assert len(alerts) == 1
    assert alerts[0].title == "t" * 80


def test_detail_exactly_400_accepted() -> None:
    """A detail of exactly 400 characters is accepted."""
    row = _row(alert_id="a", detail="d" * 400)
    alerts = read_rows({"attention": [row]})
    assert len(alerts) == 1
    assert alerts[0].detail == "d" * 400


def test_title_81_rejected() -> None:
    """A title of 81 characters is rejected."""
    row = _row(alert_id="a", title="t" * 81)
    assert read_rows({"attention": [row]}) == []


def test_empty_title_rejected() -> None:
    """An empty title is rejected."""
    row = _row(alert_id="a", title="")
    assert read_rows({"attention": [row]}) == []


def test_detail_401_rejected() -> None:
    """A detail of 401 characters is rejected."""
    row = _row(alert_id="a", detail="d" * 401)
    assert read_rows({"attention": [row]}) == []


def test_id_length_80_accepted() -> None:
    """An id of exactly 80 characters is accepted."""
    row = _row(alert_id="a" * 80)
    alerts = read_rows({"attention": [row]})
    assert len(alerts) == 1
    assert alerts[0].id == "a" * 80


def test_id_length_81_skipped() -> None:
    """An id of 81 characters is skipped."""
    row = _row(alert_id="a" * 81)
    assert read_rows({"attention": [row]}) == []


def test_multiple_valid_rows_in_order() -> None:
    """Multiple valid distinct rows are returned in order by raised_at."""
    rows = [
        _row(alert_id="b", since="2026-01-05T10:00:00+00:00"),
        _row(alert_id="a", since="2026-01-05T09:00:00+00:00"),
        _row(alert_id="c", since="2026-01-05T11:00:00+00:00"),
    ]
    alerts = read_rows({"attention": rows})
    assert len(alerts) == 3
    assert [alert.id for alert in alerts] == ["a", "b", "c"]


def test_malformed_sibling_does_not_poison_valid() -> None:
    """A malformed row beside a valid one does not poison the valid entry."""
    bad = {"id": "bad", "title": "T", "detail": "", "since": "yesterday", "page": "jobs"}
    valid = _row(alert_id="ok")
    alerts = read_rows({"attention": [bad, valid]})
    assert [alert.id for alert in alerts] == ["ok"]


def test_malformed_sibling_does_not_poison_valid_reversed() -> None:
    """A malformed row after a valid one does not poison the valid entry."""
    valid = _row(alert_id="ok")
    bad = {"id": "bad", "title": "T", "detail": "", "since": "yesterday", "page": "jobs"}
    alerts = read_rows({"attention": [valid, bad]})
    assert [alert.id for alert in alerts] == ["ok"]


def test_exact_accepted_values_and_order() -> None:
    """The accepted alerts have exact values and are in the correct order."""
    row = _row(
        alert_id="z",
        title="Z",
        detail="detail here",
        since="2026-01-05T09:00:00+00:00",
    )
    alerts = read_rows({"attention": [row]})
    assert len(alerts) == 1
    assert alerts[0].id == "z"
    assert alerts[0].title == "Z"
    assert alerts[0].detail == "detail here"
    assert alerts[0].href == "/agents"
    assert alerts[0].raised_at == dt.datetime(2026, 1, 5, 9, tzinfo=dt.UTC)
    assert alerts[0].state == "open"


def test_id_with_hyphen_accepted() -> None:
    """An id containing hyphens is accepted."""
    row = _row(alert_id="a-b-c")
    alerts = read_rows({"attention": [row]})
    assert len(alerts) == 1
    assert alerts[0].id == "a-b-c"


def test_duplicate_id_keeps_first() -> None:
    """A duplicate id keeps the first occurrence."""
    row1 = _row(alert_id="dup", since="2026-01-05T09:00:00+00:00")
    row2 = _row(alert_id="dup", title="Different", since="2026-01-05T10:00:00+00:00")
    alerts = read_rows({"attention": [row1, row2]})
    assert len(alerts) == 1
    assert alerts[0].title == "T"


def test_mixed_valid_and_malformed_no_poison() -> None:
    """Several malformed rows among valid ones do not poison valid entries."""
    rows: list[dict[str, Any]] = [
        _row(alert_id="v1"),
        {
            "id": "bad1",
            "title": 123,
            "detail": "",
            "since": "2026-01-05T09:00:00+00:00",
            "page": "jobs",
        },
        _row(alert_id="v2"),
        {"id": "bad2", "title": "T", "detail": "", "since": "not-a-date", "page": "jobs"},
        _row(alert_id="v3"),
        {"title": "T", "detail": "", "since": "2026-01-05T09:00:00+00:00", "page": "jobs"},
        _row(alert_id="v4"),
    ]
    alerts = read_rows({"attention": rows})
    assert [alert.id for alert in alerts] == ["v1", "v2", "v3", "v4"]


def test_non_ascii_title_is_printable() -> None:
    """A non-ASCII printable letter as the sole title character is accepted."""
    row = _row(alert_id="n", title="ñ")
    alerts = read_rows({"attention": [row]})
    assert len(alerts) == 1
    assert alerts[0].title == "ñ"


def test_separate_calls_for_independent_cases() -> None:
    """Separate calls use distinct ids for independent cases."""
    one = read_rows({"attention": [_row(alert_id="solo-one")]})
    two = read_rows({"attention": [_row(alert_id="solo-two")]})
    assert len(one) == 1
    assert len(two) == 1
    assert one[0].id == "solo-one"
    assert two[0].id == "solo-two"


def test_title_exactly_80_and_detail_exactly_400_together() -> None:
    """A title of 80 and detail of 400 together is accepted."""
    row = _row(
        alert_id="full",
        title="t" * 80,
        detail="d" * 400,
    )
    alerts = read_rows({"attention": [row]})
    assert len(alerts) == 1
    assert alerts[0].title == "t" * 80
    assert alerts[0].detail == "d" * 400


def test_empty_title_among_valid_not_poison() -> None:
    """An empty title row among valid ones does not poison valid entries."""
    rows = [
        _row(alert_id="good"),
        _row(alert_id="bad", title=""),
        _row(alert_id="also-good"),
    ]
    alerts = read_rows({"attention": rows})
    assert [alert.id for alert in alerts] == ["good", "also-good"]


def test_detail_401_among_valid_not_poison() -> None:
    """A 401-char detail row among valid ones does not poison valid entries."""
    rows = [
        _row(alert_id="good"),
        _row(alert_id="bad", detail="d" * 401),
        _row(alert_id="also-good"),
    ]
    alerts = read_rows({"attention": rows})
    assert [alert.id for alert in alerts] == ["good", "also-good"]


def test_id_81_among_valid_not_poison() -> None:
    """An 81-char id row among valid ones does not poison valid entries."""
    rows = [
        _row(alert_id="good"),
        _row(alert_id="a" * 81),
        _row(alert_id="also-good"),
    ]
    alerts = read_rows({"attention": rows})
    assert [alert.id for alert in alerts] == ["good", "also-good"]
