"""Property tests for to_item_detail in work_items (spec 7.2, decision 236)."""

from collections.abc import Mapping
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from control_center.backends.engine.work_items import to_item_detail

# ── helpers ────────────────────────────────────────────────────────────────

_STAGE_STATUSES = st.just("done") | st.just("running") | st.just("returned")
_GATE_STATUSES = st.just("passed") | st.just("failed") | st.just("pending") | st.just("not_reached")
_ROLES = st.just("GOV-3") | st.just("PRD-3") | st.just("ENG-1")
_STAGES = (
    st.just("D0")
    | st.just("D1")
    | st.just("D2")
    | st.just("D3")
    | st.just("D4")
    | st.just("D5")
    | st.just("D6")
    | st.just("D7")
    | st.just("D8")
    | st.just("D9")
    | st.just("D10")
)
_GATES = (
    st.just("G1")
    | st.just("G2")
    | st.just("G3")
    | st.just("G4")
    | st.just("G5a")
    | st.just("G5b")
    | st.just("G6")
    | st.just("G7")
    | st.just("G8")
)


def _make_detail(**over: Any) -> Mapping[str, Any]:
    """Build a minimal detail dict, overridden by ``over``."""
    base: dict[str, Any] = {
        "id": "WI-ABC123",
        "product": "demo",
        "title": "Login",
        "risk_class": "R1",
        "state": "active",
        "stage": "D1",
        "stage_lead": "PRD-3",
        "paused": False,
        "progress": "2/11",
        "updated": "2026-12-10T12:00:00+00:00",
        "stages": [
            {
                "stage": "D0",
                "role": "GOV-3",
                "status": "done",
                "started": "t1",
                "finished": "t2",
                "evidence_path": None,
            },
            {
                "stage": "D1",
                "role": "PRD-3",
                "status": "running",
                "started": "t3",
                "finished": None,
                "evidence_path": None,
            },
        ],
        "gates": [
            {"gate": "G1", "status": "passed"},
            {"gate": "G2", "status": "not_reached"},
        ],
        "implementation_allowed": False,
        "budget_usd": 5.0,
        "spent_usd": 0.0,
    }
    return base | over


# ── property tests ─────────────────────────────────────────────────────────


@given(
    st.lists(
        st.builds(
            dict,
            stage=_STAGES,
            role=_ROLES,
            status=_STAGE_STATUSES,
            started=st.text(min_size=1),
            finished=st.text(min_size=1) | st.none(),
            evidence_path=st.none(),
        ),
        min_size=1,
        max_size=5,
    ),
    st.lists(
        st.builds(dict, gate=_GATES, status=_GATE_STATUSES),
        min_size=0,
        max_size=5,
    ),
)
@settings(max_examples=200, deadline=None)
def test_history_has_one_event_per_stage_in_order(stages: list[dict], gates: list[dict]) -> None:
    """History has one StageEvent per stage entry, in the same order."""
    detail = _make_detail(stages=stages, gates=gates)
    result = to_item_detail(detail)
    assert len(result.history) == len(stages)
    for _i, (s, h) in enumerate(zip(stages, result.history, strict=False)):
        assert h.code == s["stage"]


@given(
    st.lists(
        st.builds(
            dict,
            stage=_STAGES,
            role=_ROLES,
            status=_STAGE_STATUSES,
            started=st.text(min_size=1),
            finished=st.text(min_size=1) | st.none(),
            evidence_path=st.none(),
        ),
        min_size=1,
        max_size=5,
    ),
    st.lists(
        st.builds(dict, gate=_GATES, status=_GATE_STATUSES),
        min_size=0,
        max_size=5,
    ),
)
@settings(max_examples=200, deadline=None)
def test_gates_has_one_check_per_gate_in_order(stages: list[dict], gates: list[dict]) -> None:
    """Gates has one GateCheck per gate entry, in the same order."""
    detail = _make_detail(stages=stages, gates=gates)
    result = to_item_detail(detail)
    assert len(result.gates) == len(gates)
    for g, gc in zip(gates, result.gates, strict=False):
        assert gc.code == g["gate"]


@given(
    st.lists(
        st.builds(
            dict,
            stage=_STAGES,
            role=_ROLES,
            status=_STAGE_STATUSES,
            started=st.text(min_size=1),
            finished=st.text(min_size=1) | st.none(),
            evidence_path=st.none(),
        ),
        min_size=1,
        max_size=5,
    ),
    st.lists(
        st.builds(dict, gate=_GATES, status=_GATE_STATUSES),
        min_size=0,
        max_size=5,
    ),
)
@settings(max_examples=200, deadline=None)
def test_gate_names_from_GATE_NAMES(stages: list[dict], gates: list[dict]) -> None:
    """Every gate check name is the GATE_NAMES entry for its code."""
    from control_center.backends.engine.work_items import GATE_NAMES

    detail = _make_detail(stages=stages, gates=gates)
    result = to_item_detail(detail)
    for gc in result.gates:
        assert gc.name == GATE_NAMES[gc.code]


@pytest.mark.xfail(strict=True, reason="BUG: duplicate not_reached gates all become waiting")
def test_at_most_one_waiting_not_reached_gate() -> None:
    """At most one gate is waiting because it was not_reached (the closing gate)."""
    detail = _make_detail(
        stage="D0",
        gates=[
            {"gate": "G1", "status": "not_reached"},
            {"gate": "G1", "status": "not_reached"},
        ],
    )
    result = to_item_detail(detail)
    # Both duplicate G1 entries become waiting instead of only the closing one
    waiting_not_reached = [
        gc for gc in result.gates if gc.state == "waiting" and gc.note == "Waiting for evidence"
    ]
    assert len(waiting_not_reached) <= 1


@given(
    st.lists(
        st.builds(
            dict,
            stage=_STAGES,
            role=_ROLES,
            status=_STAGE_STATUSES,
            started=st.text(min_size=1),
            finished=st.text(min_size=1) | st.none(),
            evidence_path=st.none(),
        ),
        min_size=1,
        max_size=5,
    ),
    st.lists(
        st.builds(dict, gate=_GATES, status=_GATE_STATUSES),
        min_size=0,
        max_size=5,
    ),
)
@settings(max_examples=200, deadline=None)
def test_product_and_review_are_none(stages: list[dict], gates: list[dict]) -> None:
    """Product and review are always None."""
    detail = _make_detail(stages=stages, gates=gates)
    result = to_item_detail(detail)
    assert result.product is None
    assert result.review is None


@given(
    st.lists(
        st.builds(
            dict,
            stage=_STAGES,
            role=_ROLES,
            status=_STAGE_STATUSES,
            started=st.text(min_size=1),
            finished=st.text(min_size=1) | st.none(),
            evidence_path=st.none(),
        ),
        min_size=1,
        max_size=5,
    ),
    st.lists(
        st.builds(dict, gate=_GATES, status=_GATE_STATUSES),
        min_size=0,
        max_size=5,
    ),
)
@settings(max_examples=200, deadline=None)
def test_diff_and_transcripts_empty(stages: list[dict], gates: list[dict]) -> None:
    """Diff and transcripts are always empty lists."""
    detail = _make_detail(stages=stages, gates=gates)
    result = to_item_detail(detail)
    assert result.diff == []
    assert result.transcripts == []


@given(
    st.lists(
        st.builds(
            dict,
            stage=_STAGES,
            role=_ROLES,
            status=_STAGE_STATUSES,
            started=st.text(min_size=1),
            finished=st.text(min_size=1) | st.none(),
            evidence_path=st.none(),
        ),
        min_size=1,
        max_size=5,
    ),
    st.lists(
        st.builds(dict, gate=_GATES, status=_GATE_STATUSES),
        min_size=0,
        max_size=5,
    ),
)
@settings(max_examples=200, deadline=None)
def test_unknown_stage_status_raises_keyerror(stages: list[dict], gates: list[dict]) -> None:
    """An unknown stage status raises KeyError."""
    bad_stages = [
        {
            "stage": "D0",
            "role": "GOV-3",
            "status": "bogus",
            "started": "t1",
            "finished": "t2",
            "evidence_path": None,
        }
    ]
    detail = _make_detail(stages=bad_stages, gates=gates)
    with pytest.raises(KeyError):
        to_item_detail(detail)


@given(
    st.lists(
        st.builds(
            dict,
            stage=_STAGES,
            role=_ROLES,
            status=_STAGE_STATUSES,
            started=st.text(min_size=1),
            finished=st.text(min_size=1) | st.none(),
            evidence_path=st.none(),
        ),
        min_size=1,
        max_size=5,
    ),
    st.lists(
        st.builds(dict, gate=_GATES, status=_GATE_STATUSES),
        min_size=0,
        max_size=5,
    ),
)
@settings(max_examples=200, deadline=None)
def test_unknown_gate_status_raises_keyerror(stages: list[dict], gates: list[dict]) -> None:
    """An unknown gate status raises KeyError."""
    bad_gates = [{"gate": "G1", "status": "bogus"}]
    detail = _make_detail(stages=stages, gates=bad_gates)
    with pytest.raises(KeyError):
        to_item_detail(detail)
