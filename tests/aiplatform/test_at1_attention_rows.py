"""The factory's rows for Brain's Today page (at1)."""

import hashlib
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import attention  # noqa: E402
import validator  # noqa: E402

NOW = datetime.fromisoformat("2026-01-02T20:00:00-05:00")
FIRST = "abcdef0123456789" + "0" * 24
OTHER = "b" * 40
FIXED = "The check after the install failed."


def case(step: str, since: str = "2026-01-02T21:30:00-05:00") -> dict[str, Any]:
    """An open case of a red main."""
    return {"step": step, "first": FIRST, "since": since}


@pytest.mark.parametrize("step", ["fix", "parked"])
def test_a_case_gives_one_row(step: str) -> None:
    """The id has the step and the time in UTC; the words are the fixed ones."""
    title, detail = attention.TEXTS[step]
    assert attention.main_rows(case(step), None, NOW) == [
        {
            "id": f"main-abcdef012345-{step}-202601030230",
            "title": title,
            "detail": detail,
            "since": "2026-01-02T21:30:00-05:00",
            "page": "jobs",
        }
    ]


def test_a_later_case_is_another_alert() -> None:
    """Dismissing one alert doesn't hide the next."""
    rows = [
        attention.main_rows(case("fix", since), None, NOW)[0]["id"]
        for since in ("2026-01-02T10:00:00+00:00", "2026-01-02T10:01:00+00:00")
    ]
    assert rows[0] != rows[1]


def test_nothing_to_say_about_main() -> None:
    """Steps that need nobody, no case and no known look give no row."""
    assert attention.main_rows(case("waiting"), None, NOW) == []
    assert attention.main_rows(case("rerun"), None, NOW) == []
    assert attention.main_rows(None, None, NOW) == []


def test_a_silent_pass() -> None:
    """Six hours is still fine; a second more is not."""
    checked = NOW - timedelta(hours=6)
    assert attention.main_rows(None, checked, NOW) == []
    checked -= timedelta(seconds=1)
    title, detail = attention.TEXTS["silent"]
    assert attention.main_rows(None, checked, NOW) == [
        {
            "id": "silent-20260102",
            "title": title,
            "detail": detail,
            "since": "2026-01-02T13:59:59-05:00",
            "page": "jobs",
        }
    ]


def test_a_silent_pass_counts_days_in_utc() -> None:
    """Late evening on the Mac is the next day in the id."""
    checked = datetime.fromisoformat("2026-01-01T23:00:00-05:00")
    assert attention.main_rows(None, checked, NOW)[0]["id"] == "silent-20260102"


def test_the_case_comes_before_the_silence() -> None:
    """Both can be true at once."""
    rows = attention.main_rows(case("parked"), NOW - timedelta(days=1), NOW)
    assert [row["id"].split("-")[0] for row in rows] == ["main", "silent"]


@pytest.mark.parametrize(
    ("failure", "detail"),
    [
        (validator.failures("", OTHER, [], [])[0], "Installed commit unknown."),
        (
            validator.failures(FIRST, OTHER, [], [])[0],
            "Installed abcdef012345 is not main bbbbbbbbbbbb.",
        ),
        (validator.failures(FIRST, FIRST, [], ["/jobs"])[0], "Page /jobs is not in Brain."),
        (
            validator.failures(
                FIRST, FIRST, [{"path": "/a_b/c-1", "status": "not_built"}], ["/a_b/c-1"]
            )[0],
            "Page /a_b/c-1 shows as not built.",
        ),
        ("page /x/../y shows as not built", FIXED),
        (f"page /{'x' * 128} is not in Brain", FIXED),
        ("page /jobs is not in Brain\nTraceback: secret", FIXED),
        ("installed commit unknown\n", FIXED),
        ("Traceback: secret", FIXED),
        ("", FIXED),
    ],
)
def test_a_failed_install(failure: str, detail: str) -> None:
    """Only the validator's own sentences are shown; anything else is replaced."""
    row = attention.install_row({"ok": False, "failures": [failure, "second"]}, "2026-01-02")
    assert row == {
        "id": f"install-{validator.signature(failure)}",
        "title": "The installed release needs a look",
        "detail": detail,
        "since": "2026-01-02",
        "page": "updates",
    }


@pytest.mark.parametrize(
    "validation",
    [
        {"ok": True, "failures": ["installed commit unknown"]},
        {"ok": False},
        {"ok": False, "failures": []},
        {"ok": False, "failures": [3]},
        {"ok": False, "failures": ["installed commit unknown", 3]},
        {"ok": False, "failures": "installed commit unknown"},
    ],
)
def test_no_row_about_the_install(validation: dict[str, Any]) -> None:
    """A good install or a report in another shape says nothing."""
    assert attention.install_row(validation, "2026-01-02") is None


def test_stuck_items() -> None:
    """Only parked items, in their order; another reason is another alert."""
    items = [
        {"id": "idea-b", "state": "parked", "note": "two fixes failed", "updated": "2026-01-02"},
        {"id": "idea-c", "state": "building", "note": "1 of 2", "updated": "2026-01-02"},
        {"id": "idea-a", "state": "parked", "note": "no plan", "updated": "2026-01-01"},
    ]
    digest = hashlib.sha256(b"two fixes failed").hexdigest()[:8]
    rows = attention.item_rows(items)
    assert rows[0] == {
        "id": f"item-idea-b-{digest}",
        "title": "A request is stuck",
        "detail": "idea-b: two fixes failed",
        "since": "2026-01-02",
        "page": "jobs",
    }
    assert [row["detail"] for row in rows[1:]] == ["idea-a: no plan"]
    again = attention.item_rows([{**items[0], "updated": "2026-01-05"}])
    assert again[0]["id"] == rows[0]["id"]
    assert attention.item_rows([{**items[0], "note": "no plan"}])[0]["id"] != rows[0]["id"]
