"""Brain's server side of the monthly recaps (rc3). Every value is made up."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from control_center.backends.errors import ConflictError, NotFoundError, StepUpRequiredError
from control_center.backends.mock.engine_records import CLOSES
from control_center.backends.mock.fixtures import recaps
from control_center.backends.ops.client import OpsClient
from control_center.backends.ops.engine import OpsEngine
from control_center.contract.recap import FinanceRecap, RecapCover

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


def september() -> FinanceRecap:
    """A recap as the daemon works it out."""
    return recaps.recaps()["2026-09"]


def test_the_figures_and_the_proof_pass_through_unchanged() -> None:
    """Brain neither rounds nor decides that Finance is unlocked."""
    covers = [{"month": "2026-09", "title": "regular"}, {"month": "2026-08", "title": None}]
    daemon = Daemon({"recaps": covers, "recap": september().model_dump(mode="json")})
    brain = engine(daemon)
    assert brain.finance_recaps("mom", "a proof").recaps == [
        RecapCover(month="2026-09", title="regular"),
        RecapCover(month="2026-08", title=None),
    ]
    assert brain.finance_recap("mom", "2026-09", "a proof") == september()
    brain.finance_recaps("owner")
    assert daemon.asked == [
        ("finance.recaps", {"principal": "mom", "proof": "a proof"}),
        ("finance.recap", {"principal": "mom", "month": "2026-09", "proof": "a proof"}),
        ("finance.recaps", {"principal": "owner", "proof": None}),
    ]


@pytest.mark.parametrize("answer", [None, {}, {"recap": None}])
def test_a_month_without_a_recap(answer: Any) -> None:
    """The page says so instead of showing an empty story."""
    with pytest.raises(NotFoundError, match="That month has no recap"):
        engine(Daemon(answer)).finance_recap("owner", "2026-09")


def test_an_answer_of_another_version_says_so_without_repeating_it() -> None:
    """The error carries nothing of the private answer."""
    odd = september().model_dump(mode="json") | {"money_out_cents": "private words"}
    for ask in (
        lambda: engine(Daemon({"recap": odd})).finance_recap("owner", "2026-09"),
        lambda: engine(Daemon({"recaps": "private words"})).finance_recaps("owner"),
        lambda: engine(Daemon(None)).finance_recaps("owner"),
    ):
        with pytest.raises(ConflictError, match="Install the update") as caught:
            ask()
        assert "private" not in str(caught.value)
        assert caught.value.__suppress_context__


def test_the_routes_on_made_up_data(client: TestClient) -> None:
    """The Owner's months are the ones with a close; the parents have none."""
    covers = client.get(f"{API}/owner/recaps").json()["recaps"]
    assert covers == [
        {"month": "2026-09", "title": "regular"},
        {"month": "2026-08", "title": "big"},
    ]
    assert [cover["month"] for cover in covers] == list(CLOSES)
    recap = client.get(f"{API}/owner/recaps/2026-09").json()
    assert recap["money_out_cents"] == sum(row["cents"] for row in recap["payments"])
    assert recap["place"]["name"] == "Blue Door Coffee"
    assert recap["compared"] and recap["quiet"]["days"] and len(recap["budgets"]) == 5
    assert len(recap["net_worth"]) == 5 and recap["net_worth_change_cents"] > 0
    assert client.get(f"{API}/mom/recaps").json() == {"recaps": []}
    for path in ("owner/recaps/2020-01", "mom/recaps/2026-09"):
        answer = client.get(f"{API}/{path}")
        assert (answer.status_code, answer.json()["error"]) == (404, "not_found")
    assert client.get(f"{API}/stranger/recaps").status_code == 422


def test_the_routes_forward_the_header(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing proof stays missing, and a refusal is the same 403 as for the page."""
    daemon = Daemon({"recaps": [], "recap": september().model_dump(mode="json")})
    brain = engine(daemon)
    mock = client.app.state.backends.engine  # type: ignore[attr-defined]
    monkeypatch.setattr(mock, "finance_recaps", brain.finance_recaps)
    monkeypatch.setattr(mock, "finance_recap", brain.finance_recap)
    for path in ("owner/recaps", "owner/recaps/2026-09"):
        assert client.get(f"{API}/{path}", headers={"X-Step-Up": "a proof"}).status_code == 200
        client.get(f"{API}/{path}")
    assert [fields["proof"] for _op, fields in daemon.asked] == ["a proof", None] * 2
    daemon.answer = StepUpRequiredError("Confirm with your passkey to open Finance.")
    for path in ("owner/recaps", "owner/recaps/2026-09"):
        answer = client.get(f"{API}/{path}")
        assert (answer.status_code, answer.json()["error"]) == (403, "step_up_required")
