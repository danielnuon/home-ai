---
id: mr3-closes-route
kind: feature
risk: R2
priority: 6
steps: 20
minutes: 20
data_class: public
depends_on: [mr1f-closes-checks]
allowed_paths:
  - src/control_center/backends/protocols.py
  - src/control_center/backends/ops/engine.py
  - src/control_center/backends/mock/engine_records.py
  - src/control_center/routes/records.py
  - src/control_center/page_sources.py
  - tests/control_center/test_mr3_closes_route.py
checks:
  - python -m pytest -q tests/control_center/test_mr3_closes_route.py tests/control_center/test_ops_finance.py tests/control_center/test_records_routes.py tests/control_center/test_page_sources.py tests/control_center/test_page_source_labels.py tests/control_center/test_ops_live.py
  - ruff check src/control_center/backends/protocols.py src/control_center/backends/ops/engine.py src/control_center/backends/mock/engine_records.py src/control_center/routes/records.py src/control_center/page_sources.py tests/control_center/test_mr3_closes_route.py
  - ruff format --check src/control_center/backends/protocols.py src/control_center/backends/ops/engine.py src/control_center/backends/mock/engine_records.py src/control_center/routes/records.py src/control_center/page_sources.py tests/control_center/test_mr3_closes_route.py
  - mypy --follow-imports=silent src/control_center/backends/protocols.py
  - pydoclint src/control_center/backends/protocols.py
  - mypy --follow-imports=silent src/control_center/backends/ops/engine.py
  - pydoclint src/control_center/backends/ops/engine.py
  - mypy --follow-imports=silent src/control_center/backends/mock/engine_records.py
  - pydoclint src/control_center/backends/mock/engine_records.py
  - mypy --follow-imports=silent src/control_center/routes/records.py
  - pydoclint src/control_center/routes/records.py
  - mypy --follow-imports=silent src/control_center/page_sources.py
  - pydoclint src/control_center/page_sources.py
---
# Brain server: the monthly closes

## Goal
Brain serves the list of filed closes and one close, from the scheduler daemon that already reads them. The work below is finished and tested: apply it exactly and change nothing else. Never write a file named in the script as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "src/control_center/backends/protocols.py",
        r"""    FigureSources,
    Obligation,
""",
        r"""    FigureSources,
    FinanceClose,
    FinanceCloses,
    Obligation,
""",
    ),
    (
        "src/control_center/backends/protocols.py",
        r'''        """The rows behind one Finance figure."""
        ...
''',
        r'''        """The rows behind one Finance figure."""
        ...

    def finance_closes(self, principal: Principal, step_up: str | None = None) -> FinanceCloses:
        """The months with a filed close, newest first."""
        ...

    def finance_close(
        self, principal: Principal, month: str, step_up: str | None = None
    ) -> FinanceClose:
        """One filed close; `NotFoundError` when that month has none."""
        ...
''',
    ),
    (
        "src/control_center/backends/ops/engine.py",
        r"""    FigureSources,
    StatementImported,
""",
        r"""    FigureSources,
    FinanceClose,
    FinanceCloses,
    StatementImported,
""",
    ),
    (
        "src/control_center/backends/ops/engine.py",
        r"""            raise NotFoundError("That figure has no sources here.")
        return finance.figure(rows)
""",
        r'''            raise NotFoundError("That figure has no sources here.")
        return finance.figure(rows)

    def finance_closes(self, principal: Principal, step_up: str | None = None) -> FinanceCloses:
        """The months with a filed close, from the scheduler daemon.

        Args:
            principal: Whose finances.
            step_up: The Owner's passkey proof, when the page asked for one.

        Returns:
            The months, newest first.
        """
        found = self._client.call("finance.closes", principal=principal, proof=step_up)
        months = found.get("months") if isinstance(found, dict) else None
        listed = months if isinstance(months, list) else []
        return FinanceCloses(months=[month for month in listed if isinstance(month, str)])

    def finance_close(
        self, principal: Principal, month: str, step_up: str | None = None
    ) -> FinanceClose:
        """One filed close, from the scheduler daemon.

        Args:
            principal: Whose finances.
            month: ``YYYY-MM``; the daemon checks it.
            step_up: The Owner's passkey proof, when the page asked for one.

        Returns:
            The close as the Markdown it was filed as.

        Raises:
            NotFoundError: Nothing is filed for that month.
        """
        found = self._client.call("finance.close", principal=principal, month=month, proof=step_up)
        text = found.get("text") if isinstance(found, dict) else None
        if not isinstance(text, str):
            raise NotFoundError("No close is filed for that month.")
        return FinanceClose(month=month, text=text)
''',
    ),
    (
        "src/control_center/backends/mock/engine_records.py",
        r"""    FigureSources,
    Interview,
""",
        r"""    FigureSources,
    FinanceClose,
    FinanceCloses,
    Interview,
""",
    ),
    (
        "src/control_center/backends/mock/engine_records.py",
        r"""import TrashItem


def _put_record(world: MockWorld, payload: Any) -> None:
""",
        r'''import TrashItem

CLOSES = {
    "2026-09": "# September 2026\n\nMoney in $6,400, money out $3,390.\n",
    "2026-08": "# August 2026\n\nMoney in $6,400, money out $3,150.\n",
}
"""The Owner's made-up monthly closes, newest first; the parents have none."""


def _put_record(world: MockWorld, payload: Any) -> None:
''',
    ),
    (
        "src/control_center/backends/mock/engine_records.py",
        r"""    @staticmethod
    def _sources(
""",
        r'''    def finance_closes(self, principal: Principal, step_up: str | None = None) -> FinanceCloses:
        """The months with a filed close, newest first.

        Args:
            principal: Whose finances.
            step_up: Ignored, as in `finance`.

        Returns:
            The months.
        """
        return FinanceCloses(months=list(CLOSES) if principal == "owner" else [])

    def finance_close(
        self, principal: Principal, month: str, step_up: str | None = None
    ) -> FinanceClose:
        """One filed close.

        Args:
            principal: Whose finances.
            month: ``YYYY-MM``.
            step_up: Ignored, as in `finance`.

        Returns:
            The close as Markdown.

        Raises:
            NotFoundError: Nothing is filed for that month.
        """
        if principal != "owner" or month not in CLOSES:
            raise NotFoundError("No close is filed for that month.")
        return FinanceClose(month=month, text=CLOSES[month])

    @staticmethod
    def _sources(
''',
    ),
    (
        "src/control_center/routes/records.py",
        r"""    FigureSources,
    InterviewAnswer,
""",
        r"""    FigureSources,
    FinanceClose,
    FinanceCloses,
    InterviewAnswer,
""",
    ),
    (
        "src/control_center/routes/records.py",
        r"""    return backends.engine.figure_sources(principal, figure_id, step_up)
""",
        r'''    return backends.engine.figure_sources(principal, figure_id, step_up)


@router.get("/finance/{principal}/closes")
def finance_closes(
    principal: Principal, backends: BackendsDep, step_up: StepUp = None
) -> FinanceCloses:
    """The months with a filed monthly close."""
    return backends.engine.finance_closes(principal, step_up)


@router.get("/finance/{principal}/closes/{month}")
def finance_close(
    principal: Principal, month: str, backends: BackendsDep, step_up: StepUp = None
) -> FinanceClose:
    """One filed monthly close."""
    return backends.engine.finance_close(principal, month, step_up)
''',
    ),
    (
        "src/control_center/page_sources.py",
        r"""    "engine.finance": "finance figures",
""",
        r"""    "engine.finance": "finance figures",
    "engine.finance_close": "one monthly close",
    "engine.finance_closes": "the monthly closes",
""",
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Write tests/control_center/test_mr3_closes_route.py with this text.
```python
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
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. The reviewer regenerates `schema.d.ts`; your sandbox has no Node.

## Done when
Every check above passes in /work. Then submit.
