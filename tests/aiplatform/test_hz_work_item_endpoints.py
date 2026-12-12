"""Fuzz tests for WorkItemOps (slice 11.2, decision 236)."""

import sqlite3
import threading
from datetime import UTC, datetime
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from aiplatform.development.work_items import WorkItems
from aiplatform.pipeline_engine.endpoints import EndpointError
from aiplatform.pipeline_engine.work_item_endpoints import MAX_TITLE, WorkItemOps


class Audit:
    """Collects audit events."""

    def __init__(self) -> None:
        """Start empty."""
        self.events: list[dict[str, Any]] = []

    def emit(self, event: dict[str, Any]) -> None:
        """Keep ``event``."""
        self.events.append(event)


@pytest.fixture
def ops() -> WorkItemOps:
    """Work-item ops over an in-memory tasks.db."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    lock = threading.RLock()
    items = WorkItems(conn, clock=lambda: datetime(2026, 12, 10, tzinfo=UTC), lock=lock)
    return WorkItemOps(items, lock, Audit())  # type: ignore[arg-type]


# ── Strategies ──────────────────────────────────────────────────────────────

_valid_product = st.from_regex(r"^[a-z][a-z0-9-]{2,31}$", fullmatch=True).filter(
    lambda p: "--" not in p and not p.endswith("-")
)

_invalid_product = st.one_of(
    st.just(""),
    st.just("bad--slug"),
    st.just("bad-"),
    st.just("UPPER"),
    st.just("a"),
    st.just("ab"),
    st.just("a" * 33),
    st.just("1starts-with-digit"),
)

_valid_risk = st.just("R0") | st.just("R1")
_invalid_risk = st.just("R2") | st.just("R3") | st.just("X") | st.just("")

_valid_title = st.text(min_size=1, max_size=MAX_TITLE).filter(lambda t: t.strip())
_empty_title = st.just("")
_long_title = st.text(min_size=MAX_TITLE + 1, max_size=MAX_TITLE + 10)


# ── Tests ───────────────────────────────────────────────────────────────────


@given(product=_valid_product, title=_valid_title, risk=_valid_risk)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_work_item_new_returns_id_or_raises_endpoint_error(
    ops: WorkItemOps, product: str, title: str, risk: str
) -> None:
    """work.item.new either returns a dict with an 'id' key or raises EndpointError."""
    result = ops.ops()["work.item.new"]({"product": product, "title": title, "risk_class": risk})
    assert "id" in result


@given(product=_valid_product, title=_valid_title, risk=_valid_risk)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_work_item_new_accepted_titles_are_stripped(
    ops: WorkItemOps, product: str, title: str, risk: str
) -> None:
    """Accepted titles are stripped of leading/trailing whitespace."""
    padded = "  " + title + "  "
    wid = ops.ops()["work.item.new"]({"product": product, "title": padded, "risk_class": risk})[
        "id"
    ]
    detail = ops.ops()["work.item"]({"id": wid})["item"]
    assert detail["title"] == title.strip()


@given(product=_valid_product, title=_valid_title, risk=_valid_risk)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_work_item_new_title_length_capped_at_max_title(
    ops: WorkItemOps, product: str, title: str, risk: str
) -> None:
    """A title longer than MAX_TITLE characters is refused."""
    with pytest.raises(EndpointError):
        ops.ops()["work.item.new"](
            {"product": product, "title": "a" * (MAX_TITLE + 1), "risk_class": risk}
        )


@given(product=_invalid_product, title=_valid_title, risk=_valid_risk)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_work_item_new_refuses_invalid_product_slug(
    ops: WorkItemOps, product: str, title: str, risk: str
) -> None:
    """An invalid product slug raises EndpointError."""
    with pytest.raises(EndpointError):
        ops.ops()["work.item.new"]({"product": product, "title": title, "risk_class": risk})


@given(product=_valid_product, title=_valid_title, risk=_invalid_risk)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_work_item_new_refuses_non_r0_r1_risk_class(
    ops: WorkItemOps, product: str, title: str, risk: str
) -> None:
    """Classes other than R0 and R1 are refused."""
    with pytest.raises(EndpointError):
        ops.ops()["work.item.new"]({"product": product, "title": title, "risk_class": risk})


@given(product=_valid_product, title=_valid_title, risk=_valid_risk)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_work_item_new_starts_at_d0(ops: WorkItemOps, product: str, title: str, risk: str) -> None:
    """A created item starts at D0."""
    wid = ops.ops()["work.item.new"]({"product": product, "title": title, "risk_class": risk})["id"]
    detail = ops.ops()["work.item"]({"id": wid})["item"]
    assert detail["stage"] == "D0"


@given(
    command=st.just("pause") | st.just("resume") | st.just("cancel"),
    fake_id=st.text(min_size=1, max_size=20),
)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_pause_resume_cancel_on_unknown_id_raises(
    ops: WorkItemOps, command: str, fake_id: str
) -> None:
    """Pause, resume and cancel on an unknown id raise EndpointError."""
    with pytest.raises(EndpointError):
        ops.ops()[f"work.item.{command}"]({"id": fake_id})


@given(product=_valid_product, title=_valid_title, risk=_valid_risk)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_work_item_new_adds_one_audit_event(
    ops: WorkItemOps, product: str, title: str, risk: str
) -> None:
    """A successful work.item.new adds exactly one owner_command audit event."""
    initial_count = len(ops.audit.events)
    ops.ops()["work.item.new"]({"product": product, "title": title, "risk_class": risk})
    assert len(ops.audit.events) == initial_count + 1
    assert ops.audit.events[-1]["event"] == "owner_command"
    assert ops.audit.events[-1]["command"] == "work_item.new"


@given(product=_invalid_product, title=_valid_title, risk=_valid_risk)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_refused_work_item_new_adds_no_audit_event(
    ops: WorkItemOps, product: str, title: str, risk: str
) -> None:
    """A refused work.item.new adds no audit event."""
    initial_count = len(ops.audit.events)
    with pytest.raises(EndpointError):
        ops.ops()["work.item.new"]({"product": product, "title": title, "risk_class": risk})
    assert len(ops.audit.events) == initial_count


@given(product=_valid_product, risk=_valid_risk)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_work_item_new_title_empty_refused(ops: WorkItemOps, product: str, risk: str) -> None:
    """An empty title is refused."""
    with pytest.raises(EndpointError):
        ops.ops()["work.item.new"]({"product": product, "title": "", "risk_class": risk})
