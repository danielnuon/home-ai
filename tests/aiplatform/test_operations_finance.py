"""Finance reads for Brain on the scheduler daemon (decision 237).

``finance_view``'s bodies are queue tasks; these tests stand them in with recorders, so they
check only the access rules, the principal mapping and the answers' shape.
"""

import datetime as dt
import os
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from aiplatform.operations import finance_ops
from aiplatform.personal import finance_view
from aiplatform.personal.restricted import Caller, open_restricted

TODAY = dt.date(2026, 12, 10)
OFF = {"stepup.restricted_views": "off"}


def _store(tmp_path: Path, principals: list[tuple[str, str]]) -> Path:
    path = tmp_path / "personal-restricted.db"
    conn = open_restricted(Caller("tools", restricted_scope=True), path)
    for pid, rel in principals:
        conn.execute(
            "INSERT INTO principals (id, display_name, relationship) VALUES (?, ?, ?)",
            (pid, pid, rel),
        )
    conn.close()
    return path


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    """Record the store principal each view and figure read is for."""
    calls: list[tuple[Any, ...]] = []

    def view(_conn: sqlite3.Connection, pid: str, today: dt.date) -> finance_view.CashFlow:
        calls.append(("view", pid, today))
        zero = finance_view.Figure("x", pid, 0, "f", ())
        return finance_view.CashFlow("2026-12", zero, zero)

    def rows(_conn: sqlite3.Connection, pid: str, figure_id: str, _t: dt.date) -> None:
        calls.append(("rows", pid, figure_id))

    monkeypatch.setattr(finance_view, "view", view)
    monkeypatch.setattr(finance_view, "figure_rows", rows)
    return calls


def test_owner_is_the_self_principal(tmp_path: Path, seen: list[tuple[Any, ...]]) -> None:
    """Brain's owner reads the store's ``self`` principal; mom reads ``mom``."""
    path = _store(tmp_path, [("me", "self"), ("mom", "parent")])
    answer = finance_ops.overview("owner", OFF, path=path, today=TODAY)
    assert answer["view"]["month"] == "2026-12"
    finance_ops.overview("mom", OFF, path=path, today=TODAY)
    assert [c[1] for c in seen] == ["me", "mom"]


def test_missing_principal_or_file_is_empty(tmp_path: Path, seen: list[tuple[Any, ...]]) -> None:
    """No file, or no such principal (no ``self`` row yet): an empty page, never another's."""
    absent = tmp_path / "none.db"
    assert finance_ops.overview("owner", OFF, path=absent, today=TODAY) == {"view": None}
    assert not absent.exists()
    path = _store(tmp_path, [("mom", "parent")])
    assert finance_ops.overview("owner", OFF, path=path, today=TODAY) == {"view": None}
    assert finance_ops.overview("dad", OFF, path=path, today=TODAY) == {"view": None}
    assert finance_ops.sources("dad", "net-worth", OFF, path=path, today=TODAY) == {"figure": None}
    assert seen == []


def test_step_up_setting_fails_closed(tmp_path: Path, seen: list[tuple[Any, ...]]) -> None:
    """Unless the setting is ``off`` (also when unknown), the read needs ``stepped_up``."""
    path = _store(tmp_path, [("me", "self")])
    for settings in ({}, {"stepup.restricted_views": "on"}, {"stepup.restricted_views": "Off"}):
        assert finance_ops.needs_step_up(settings)
        with pytest.raises(finance_ops.FinanceStepUpError, match="passkey"):
            finance_ops.overview("owner", settings, path=path, today=TODAY)
        with pytest.raises(finance_ops.FinanceStepUpError, match="passkey"):
            finance_ops.sources("owner", "net-worth", settings, path=path, today=TODAY)
    assert seen == []
    assert not finance_ops.needs_step_up(OFF)
    on = {"stepup.restricted_views": "on"}
    assert finance_ops.overview("owner", on, path=path, today=TODAY, stepped_up=True)["view"]
    finance_ops.sources("owner", "net-worth", on, path=path, today=TODAY, stepped_up=True)
    assert seen == [("view", "me", TODAY), ("rows", "me", "net-worth")]


def test_refusals(tmp_path: Path, seen: list[tuple[Any, ...]]) -> None:
    """Unknown principal, open permissions and an old store are refused in words."""
    path = _store(tmp_path, [("me", "self")])
    with pytest.raises(finance_ops.FinanceRefusedError, match="Unknown principal"):
        finance_ops.overview("me", OFF, path=path, today=TODAY)
    os.chmod(path, 0o644)
    with pytest.raises(finance_ops.FinanceRefusedError, match="permissions"):
        finance_ops.overview("owner", OFF, path=path, today=TODAY)
    os.chmod(path, 0o600)
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute("PRAGMA user_version = 1")
    conn.close()
    with pytest.raises(finance_ops.FinanceRefusedError, match="version"):
        finance_ops.overview("owner", OFF, path=path, today=TODAY)
    assert seen == []


def test_sources_pass_the_figure_id(tmp_path: Path, seen: list[tuple[Any, ...]]) -> None:
    """The figure id reaches ``figure_rows`` unchanged; None comes back as no figure."""
    path = _store(tmp_path, [("me", "self")])
    assert finance_ops.sources("owner", "cash-2026-11", OFF, path=path, today=TODAY) == {
        "figure": None
    }
    assert seen == [("rows", "me", "cash-2026-11")]
