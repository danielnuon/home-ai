"""Brain's server side of the filed monthly closes (mr3)."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from control_center.backends.errors import NotFoundError, StepUpRequiredError
from control_center.backends.ops.client import OpsClient
from control_center.backends.ops.engine import OpsEngine
from control_center.contract.records import FinanceClose, FinanceCloses

API = "/api/v1/finance"


class Daemon(OpsClient):
    """A scheduler daemon that remembers what Brain asked and gives one answer."""

    def __init__(self, answer: Any) -> None:
        """The answer, or the error to raise."""
        super().__init__(Path("/nowhere"))
        self.answer = answer
        self.asked: list[tuple[str, dict[str, Any]]] = []

    def call(self, op: str, *, wait: float = 5.0, **fields: Any) -> Any:
        """Remember the question."""
        self.asked.append((op, fields))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def engine(daemon: Daemon) -> OpsEngine:
    """The installed Brain's engine on this daemon; nothing else of it is used here."""
    found = OpsEngine.__new__(OpsEngine)
    found._client = daemon
    return found


def test_the_proof_goes_to_the_daemon_unchanged() -> None:
    """Brain never decides on its own that Finance is unlocked."""
    daemon = Daemon({"months": ["2026-02", "2026-01"], "text": "# January"})
    brain = engine(daemon)
    assert brain.finance_closes("mom", "a proof") == FinanceCloses(months=["2026-02", "2026-01"])
    read = brain.finance_close("mom", "2026-01", "a proof")
    assert read == FinanceClose(month="2026-01", text="# January")
    brain.finance_closes("owner")
    assert daemon.asked == [
        ("finance.closes", {"principal": "mom", "proof": "a proof"}),
        ("finance.close", {"principal": "mom", "month": "2026-01", "proof": "a proof"}),
        ("finance.closes", {"principal": "owner", "proof": None}),
    ]


def test_a_locked_finance_stays_locked() -> None:
    """The daemon's answer that the passkey is needed reaches the page."""
    brain = engine(Daemon(StepUpRequiredError("Confirm with your passkey to open Finance.")))
    with pytest.raises(StepUpRequiredError):
        brain.finance_closes("owner")
    with pytest.raises(StepUpRequiredError):
        brain.finance_close("owner", "2026-01")


@pytest.mark.parametrize(
    ("answer", "months"),
    [
        (None, []),
        ({}, []),
        ({"months": None}, []),
        ({"months": "2026-01"}, []),
        ({"months": ["2026-02", 7, None, "2026-01"]}, ["2026-02", "2026-01"]),
    ],
)
def test_an_odd_list_never_breaks_the_page(answer: Any, months: list[str]) -> None:
    """Only text entries of a list are months."""
    assert engine(Daemon(answer)).finance_closes("owner").months == months


@pytest.mark.parametrize("answer", [None, {}, {"text": None}, {"text": 7}])
def test_no_close_for_that_month(answer: Any) -> None:
    """Nothing is filed, or the file failed a check."""
    with pytest.raises(NotFoundError, match="No close is filed for that month"):
        engine(Daemon(answer)).finance_close("owner", "2026-01")


def test_an_empty_close_is_a_close() -> None:
    """An empty file is still filed."""
    assert engine(Daemon({"text": ""})).finance_close("owner", "2026-01").text == ""


def test_the_routes_on_made_up_data(client: TestClient) -> None:
    """The Owner has two months, the parents none."""
    months = client.get(f"{API}/owner/closes").json()["months"]
    assert len(months) == 2
    assert months == sorted(months, reverse=True)
    for month in months:
        close = client.get(f"{API}/owner/closes/{month}").json()
        assert close["month"] == month
        assert close["text"].startswith("# ")
    assert client.get(f"{API}/mom/closes").json() == {"months": []}
    for path in ("owner/closes/2020-01", f"mom/closes/{months[0]}"):
        answer = client.get(f"{API}/{path}")
        assert (answer.status_code, answer.json()["error"]) == (404, "not_found")
    assert client.get(f"{API}/stranger/closes").status_code == 422


def test_the_routes_forward_the_header(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing proof stays missing, and a refusal is the same 403 as for the page."""
    daemon = Daemon({"months": [], "text": "x"})
    brain = engine(daemon)
    mock = client.app.state.backends.engine  # type: ignore[attr-defined]
    monkeypatch.setattr(mock, "finance_closes", brain.finance_closes)
    monkeypatch.setattr(mock, "finance_close", brain.finance_close)
    for path in ("owner/closes", "owner/closes/2026-01"):
        assert client.get(f"{API}/{path}", headers={"X-Step-Up": "a proof"}).status_code == 200
        client.get(f"{API}/{path}")
    assert [fields["proof"] for _op, fields in daemon.asked] == ["a proof", None] * 2
    daemon.answer = StepUpRequiredError("Confirm with your passkey to open Finance.")
    for path in ("owner/closes", "owner/closes/2026-01"):
        answer = client.get(f"{API}/{path}")
        assert (answer.status_code, answer.json()["error"]) == (403, "step_up_required")
