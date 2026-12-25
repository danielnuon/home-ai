"""The scheduler daemon's monthly recaps for Brain (rc2). Every value is made up."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from aiplatform.operations import finance_closes, finance_ops, finance_recaps
from aiplatform.operations.service import OpsService
from aiplatform.personal.restricted import RESTRICTED_TRACKED, Caller, open_restricted
from aiplatform.personal.store import Records
from tests.aiplatform.restricted_world import account, balance, txn

OFF = {"stepup.restricted_views": "off"}
ON = {"stepup.restricted_views": "on"}


@pytest.fixture
def store(tmp_path: Path) -> Path:
    """The Owner (id ``me``) with payments in two months, and mom with one."""
    path = tmp_path / "personal-restricted.db"
    conn = open_restricted(Caller("tools", restricted_scope=True), path)
    for pid, relationship in (("me", "self"), ("mom", "parent")):
        conn.execute(
            "INSERT INTO principals (id, display_name, relationship) VALUES (?, ?, ?)",
            (pid, pid, relationship),
        )
    records = Records(conn, clock=lambda: "2026-02-01T08:00:00Z", tracked=RESTRICTED_TRACKED)
    account(records, "me", "mine")
    account(records, "mom", "hers")
    txn(records, "mine", "2025-12-05", -100, "Corner", "Food")
    for day in range(1, 11):
        txn(records, "mine", f"2026-01-{day:02d}", -100, "Corner", "Food")
    txn(records, "hers", "2026-01-05", -777, "Market", "Food")
    for acct in ("mine", "hers"):
        balance(records, acct, "2026-02-01", 0)
    conn.close()
    return path


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """Two months filed for the Owner and one for mom."""
    folder = tmp_path / "monthly"
    folder.mkdir()
    for name in ("2025-12-me.md", "2026-01-me.md", "2026-01-mom.md"):
        (folder / name).touch()
    return folder


def test_the_filed_months_with_their_titles(store: Path, folder: Path) -> None:
    """Newest first, and only the principal asked for."""
    found = finance_recaps.list_recaps("owner", OFF, path=store, folder=folder)
    assert found == {
        "recaps": [{"month": "2026-01", "title": "regular"}, {"month": "2025-12", "title": "big"}]
    }
    hers = finance_recaps.list_recaps("mom", OFF, path=store, folder=folder)
    assert hers == {"recaps": [{"month": "2026-01", "title": "big"}]}


def test_a_year_of_covers(store: Path, folder: Path) -> None:
    """The oldest months are the ones left out."""
    for month in range(1, 13):
        (folder / f"2025-{month:02d}-me.md").touch()
    found = finance_recaps.list_recaps("owner", OFF, path=store, folder=folder)["recaps"]
    assert (len(found), found[0]["month"], found[-1]["month"]) == (12, "2026-01", "2025-02")


def test_one_month(store: Path, folder: Path) -> None:
    """The recap is plain data that the socket can carry, with nobody else's payments."""
    found = finance_recaps.read_recap("owner", "2026-01", OFF, path=store, folder=folder)
    recap = json.loads(json.dumps(found))["recap"]
    assert (recap["month"], recap["money_out_cents"], recap["title"]) == (
        "2026-01",
        1000,
        "regular",
    )
    assert recap["place"] == {"name": "Corner", "visits": 10, "cents": 1000, "weekday": None}
    assert {payment["place"] for payment in recap["payments"]} == {"Corner"}


@pytest.mark.parametrize("month", ["2026-02", "2025-11", "", "../2026-01", "2026-01-me"])
def test_only_a_filed_month(store: Path, folder: Path, month: str) -> None:
    """The store isn't asked about a month without a close."""
    found = finance_recaps.read_recap("owner", month, OFF, path=store, folder=folder)
    assert found == {"recap": None}


def test_no_store_and_no_principal(store: Path, folder: Path, tmp_path: Path) -> None:
    """Before the first import there is nothing; a principal who isn't there has nothing."""
    for principal, path in (("owner", tmp_path / "none.db"), ("dad", store)):
        listed = finance_recaps.list_recaps(principal, OFF, path=path, folder=folder)
        read = finance_recaps.read_recap(principal, "2026-01", OFF, path=path, folder=folder)
        assert (listed, read) == ({"recaps": []}, {"recap": None})


@pytest.mark.parametrize("settings", [ON, {}])
def test_the_passkey_comes_first(
    store: Path, folder: Path, monkeypatch: pytest.MonkeyPatch, settings: dict[str, str]
) -> None:
    """Without it the folder isn't looked at, and an unknown principal is refused."""
    looked: list[object] = []
    monkeypatch.setattr(finance_closes.os, "listdir", looked.append)
    with pytest.raises(finance_ops.FinanceStepUpError):
        finance_recaps.list_recaps("owner", settings, path=store, folder=folder)
    with pytest.raises(finance_ops.FinanceStepUpError):
        finance_recaps.read_recap("owner", "2026-01", settings, path=store, folder=folder)
    with pytest.raises(finance_ops.FinanceRefusedError):
        finance_recaps.list_recaps("me", OFF, path=store, folder=folder)
    assert looked == []


def test_no_file_stays_open(store: Path, folder: Path) -> None:
    """Every answer closes the store again."""
    before = len(os.listdir("/dev/fd"))
    finance_recaps.list_recaps("owner", OFF, path=store, folder=folder)
    for month in ("2026-01", "2026-09"):
        finance_recaps.read_recap("owner", month, OFF, path=store, folder=folder)
        finance_recaps.read_recap("dad", month, OFF, path=store, folder=folder)
    assert len(os.listdir("/dev/fd")) == before


def daemon(store: Path, folder: Path, kill: dict[str, bool]) -> Any:
    """Brain's requests to a daemon on this store, whose gate takes the proof ``good``."""
    service = OpsService(
        scheduler=None,  # type: ignore[arg-type]  # finance reads never touch it
        rules=[],
        watchdog_status=folder / "none.json",
        backup_status=folder / "none.json",
        callers=frozenset({1}),
        gate=lambda op: ON if op == "settings" else kill,
        clock=lambda: datetime(2026, 2, 2, 12, tzinfo=UTC),
        redeem_view_proof=lambda proof: proof == "good",
        restricted_path=store,
        monthly_dir=folder,
    )
    return lambda op, **fields: service.handle(1, {"op": op, "principal": "owner", **fields})


def test_the_daemon_answers_both(store: Path, folder: Path) -> None:
    """One proof opens the covers and then a month; the kill switch locks both again."""
    kill = {"all": False}
    ask = daemon(store, folder, kill)
    assert ask("finance.recaps")["error"] == "step_up_required"
    assert ask("finance.recap", month="2026-01", proof="bad")["error"] == "step_up_required"
    listed = ask("finance.recaps", proof="good")
    assert [entry["month"] for entry in listed["result"]["recaps"]] == ["2026-01", "2025-12"]
    assert ask("finance.recap", month="2026-01")["result"]["recap"]["money_out_cents"] == 1000
    for fields in ({}, {"month": None}, {"month": ["2026-01"]}):
        assert ask("finance.recap", **fields) == {"ok": True, "result": {"recap": None}}
    kill["all"] = True
    assert ask("finance.recaps", proof="good")["error"] == "step_up_required"
    assert ask("finance.recap", month="2026-01")["error"] == "step_up_required"
