"""Deterministic local escalation across interleaved turn sequences.

Uses Hypothesis to generate sequences of trusted signals with two step ids and
independent shadow max tiers per step. Asserts the difficulty router's rules
(8.10) hold: hints or >=2 gate failures yield at least T2, R2 or one failure
yields at least T1, role_tier alone never escalates, no cross-step bleed,
and no T3 is ever produced.
"""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.inference.router import Router, Signals

TIER_ORDER = {"T0": 0, "T1": 1, "T2": 2, "T3": 3}


def _make_router() -> Router:
    """A router with no worker or ledger, for nominate-only testing."""
    return Router(worker=None, ledger=None, roles={})


def _expected_tier(sig: Signals) -> str:
    """Compute the tier from signals alone, without step up."""
    if sig.owner_hint or sig.failed_gates >= 2:
        return "T2"
    if sig.failed_gates == 1 or sig.risk_class == "R2":
        return "T1"
    return "T0"


def _apply_step_max(tier: str, step_id: str, shadow: dict[str, str]) -> str:
    """Apply the up-only step rule, updating shadow in place."""
    if step_id:
        shadow_max = shadow.get(step_id, "T0")
        if TIER_ORDER[tier] < TIER_ORDER[shadow_max]:
            tier = shadow_max
        shadow[step_id] = tier
    return tier


def _check_sequence(signals_list: list[Signals]) -> None:
    """Verify deterministic escalation rules hold across a sequence."""
    router = _make_router()
    shadow_tiers: dict[str, str] = {}

    for sig in signals_list:
        nomination = router.nominate(sig)

        # No T3 is ever produced by nominate
        assert nomination.tier != "T3", f"nominate produced T3 for signals {sig}"

        expected = _expected_tier(sig)
        expected = _apply_step_max(expected, sig.step_id, shadow_tiers)
        assert nomination.tier == expected, (
            f"Expected {expected} but got {nomination.tier} for signals {sig}"
        )

        # role_tier alone never escalates
        if not sig.owner_hint and sig.failed_gates < 1 and sig.risk_class != "R2":
            assert nomination.tier == "T0" or (
                sig.step_id and shadow_tiers.get(sig.step_id, "T0") != "T0"
            ), f"role_tier alone should not escalate, got {nomination.tier}"

    # No cross-step bleed: each step's tier is independent
    router2 = _make_router()
    shadow_a: dict[str, str] = {}
    shadow_b: dict[str, str] = {}

    for sig in signals_list:
        if sig.step_id == "step_a":
            expected = _expected_tier(sig)
            expected = _apply_step_max(expected, sig.step_id, shadow_a)
            assert router2.nominate(sig).tier == expected
        elif sig.step_id == "step_b":
            expected = _expected_tier(sig)
            expected = _apply_step_max(expected, sig.step_id, shadow_b)
            assert router2.nominate(sig).tier == expected


@given(
    st.lists(
        st.builds(
            Signals,
            owner_hint=st.booleans(),
            risk_class=st.one_of(st.just(""), st.just("R2")),
            failed_gates=st.integers(0, 3),
            step_id=st.one_of(st.just(""), st.just("step_a"), st.just("step_b")),
            role_tier=st.one_of(st.just(""), st.just("T1"), st.just("T2"), st.just("T3")),
        ),
        min_size=1,
        max_size=50,
    )
)
@settings(max_examples=100)
def test_nominate_sequence_properties(signals_list: list[Signals]) -> None:
    """Deterministic escalation rules hold across a sequence of signals."""
    _check_sequence(signals_list)


@given(
    st.lists(
        st.builds(
            Signals,
            owner_hint=st.booleans(),
            risk_class=st.just(""),
            failed_gates=st.integers(0, 3),
            step_id=st.just("step_a"),
            role_tier=st.one_of(st.just(""), st.just("T1"), st.just("T2"), st.just("T3")),
        ),
        min_size=1,
        max_size=30,
    )
)
@settings(max_examples=100)
def test_ignored_role_tiers_increments(signals_list: list[Signals]) -> None:
    """ignored_role_tiers counts each signal with a non-empty role_tier."""
    router = _make_router()
    expected_count = sum(1 for s in signals_list if s.role_tier)

    for sig in signals_list:
        router.nominate(sig)

    assert router.ignored_role_tiers == expected_count


@given(
    st.lists(
        st.builds(
            Signals,
            owner_hint=st.booleans(),
            risk_class=st.just(""),
            failed_gates=st.integers(0, 3),
            step_id=st.just("step_a"),
            role_tier=st.just(""),
        ),
        min_size=1,
        max_size=30,
    )
)
@settings(max_examples=100)
def test_no_ignored_role_tiers_when_empty(signals_list: list[Signals]) -> None:
    """ignored_role_tiers stays zero when no role_tier is set."""
    router = _make_router()

    for sig in signals_list:
        router.nominate(sig)

    assert router.ignored_role_tiers == 0


@given(
    st.lists(
        st.builds(
            Signals,
            owner_hint=st.just(False),
            risk_class=st.just(""),
            failed_gates=st.integers(0, 3),
            step_id=st.one_of(st.just(""), st.just("step_a"), st.just("step_b")),
            role_tier=st.just(""),
        ),
        min_size=1,
        max_size=50,
    )
)
@settings(max_examples=100)
def test_no_cross_step_bleed(signals_list: list[Signals]) -> None:
    """A step's tier never drops and does not affect other steps."""
    router = _make_router()
    step_a_tiers: list[str] = []
    step_b_tiers: list[str] = []

    for sig in signals_list:
        nom = router.nominate(sig)
        if sig.step_id == "step_a":
            step_a_tiers.append(nom.tier)
        elif sig.step_id == "step_b":
            step_b_tiers.append(nom.tier)

    # Each step's tier sequence is non-decreasing
    for tier_seq in (step_a_tiers, step_b_tiers):
        for i in range(1, len(tier_seq)):
            assert TIER_ORDER[tier_seq[i]] >= TIER_ORDER[tier_seq[i - 1]], (
                f"Tier dropped in sequence: {tier_seq}"
            )


@given(
    st.lists(
        st.builds(
            Signals,
            owner_hint=st.just(False),
            risk_class=st.just(""),
            failed_gates=st.just(0),
            step_id=st.just("step_a"),
            role_tier=st.one_of(st.just(""), st.just("T1"), st.just("T2"), st.just("T3")),
        ),
        min_size=1,
        max_size=30,
    )
)
@settings(max_examples=100)
def test_no_escalation_for_role_tier_alone(signals_list: list[Signals]) -> None:
    """When only role_tier is set, tier stays T0 (no escalation)."""
    router = _make_router()

    for sig in signals_list:
        nom = router.nominate(sig)
        assert nom.tier == "T0", f"role_tier alone should not escalate, got {nom.tier}"


@given(
    st.lists(
        st.builds(
            Signals,
            owner_hint=st.just(False),
            risk_class=st.just(""),
            failed_gates=st.integers(0, 3),
            step_id=st.just("step_a"),
            role_tier=st.just(""),
        ),
        min_size=1,
        max_size=30,
    )
)
@settings(max_examples=100)
def test_no_t3_from_nominate(signals_list: list[Signals]) -> None:
    """Nominate never produces T3 regardless of inputs."""
    router = _make_router()

    for sig in signals_list:
        nom = router.nominate(sig)
        assert nom.tier != "T3", f"nominate produced T3 for signals {sig}"


@given(
    st.lists(
        st.builds(
            Signals,
            owner_hint=st.just(False),
            risk_class=st.just(""),
            failed_gates=st.integers(0, 3),
            step_id=st.just("step_a"),
            role_tier=st.just(""),
        ),
        min_size=1,
        max_size=30,
    )
)
@settings(max_examples=100)
def test_hints_and_gates_yield_at_least_t2(signals_list: list[Signals]) -> None:
    """Owner hint or >=2 failed gates yield at least T2."""
    router = _make_router()

    for sig in signals_list:
        nom = router.nominate(sig)
        if sig.owner_hint or sig.failed_gates >= 2:
            assert nom.tier in ("T2",), f"hint or >=2 gates should yield T2, got {nom.tier}"


@given(
    st.lists(
        st.builds(
            Signals,
            owner_hint=st.just(False),
            risk_class=st.just("R2"),
            failed_gates=st.integers(0, 1),
            step_id=st.just("step_a"),
            role_tier=st.just(""),
        ),
        min_size=1,
        max_size=30,
    )
)
@settings(max_examples=100)
def test_r2_or_one_gate_yields_at_least_t1(signals_list: list[Signals]) -> None:
    """R2 risk class or one failed gate yields at least T1."""
    router = _make_router()

    for sig in signals_list:
        nom = router.nominate(sig)
        if sig.risk_class == "R2" or sig.failed_gates == 1:
            assert nom.tier in ("T1", "T2"), (
                f"R2 or 1 gate should yield at least T1, got {nom.tier}"
            )
