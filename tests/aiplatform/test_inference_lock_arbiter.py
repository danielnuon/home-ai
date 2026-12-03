"""``models.lock`` checks and the arbiter's pool modes (spec 22.5, 8.3 to 8.5; 24.1 Phase 2)."""

import dataclasses
from pathlib import Path

import pytest

from aiplatform.inference import lock as lockmod
from aiplatform.inference.arbiter import ArbiterSettings, Mode, SwitchRefused
from aiplatform.inference.families import GB, POOL_BYTES, Family
from tests.aiplatform.inference_world import make_arbiter, make_engine, make_lock


def test_lock_round_trips_through_json(tmp_path: Path) -> None:
    """A written lock loads back unchanged and passes its checks."""
    lock = make_lock()
    path = tmp_path / "models.lock"
    lockmod.dump(lock, path)
    loaded = lockmod.load(path)
    assert loaded.assignments == lock.assignments
    assert loaded.catalog == lock.catalog
    assert lockmod.check(loaded) == []


def test_review_must_reuse_code_by_default() -> None:
    """With models.review.independent off, REVIEW on another model is refused (8.2 step 5)."""
    lock = make_lock()
    lock.assignments[Family.REVIEW] = lockmod.Assignment("gemma")
    assert any("reuse the CODE model" in p for p in lockmod.check(lock))
    assert lockmod.check(lock, review_independent=True) == []


def test_independent_review_must_differ_in_family() -> None:
    """With the option on, a same-family REVIEW model is refused."""
    lock = make_lock()
    assert any("different model family" in p for p in lockmod.check(lock, review_independent=True))


def test_lock_refuses_a_resident_set_over_the_pool() -> None:
    """A resident set whose weights and KV pass 42GB fails the check (8.3)."""
    lock = make_lock()
    lock.resident_set = ["conv", "embed", "coder"]
    assert any("exceed the 42GB pool" in p for p in lockmod.check(lock))


def test_lock_refuses_unknown_models_and_large_fallback(tmp_path: Path) -> None:
    """Names outside the catalog, and a fallback over 10GB, are refused; load raises."""
    lock = make_lock()
    lock.pins = {"ENG-1": "nope"}
    assert "nope is not in the catalog" in lockmod.check(lock)
    lock = make_lock()
    lock.fallback = "gemma"
    assert any("fallback" in p for p in lockmod.check(lock))
    path = tmp_path / "models.lock"
    lockmod.dump(lock, path)
    with pytest.raises(ValueError, match="fallback"):
        lockmod.load(path)


def test_start_caps_the_engine_and_enters_mode_l() -> None:
    """The worker's engine is capped at 42GB and the resident set loads (8.4)."""
    arbiter, engine, _ = make_arbiter()
    assert engine.limit == POOL_BYTES
    assert arbiter.mode is Mode.L
    assert engine.loaded == {"conv", "embed"}


@pytest.mark.parametrize(
    ("mode", "family"), [(Mode.S, Family.CODE), (Mode.I, None), (Mode.F, None)]
)
def test_mode_switches_and_back(mode: Mode, family: Family | None) -> None:
    """L→S→L, L→I→L and L→F→L work, and the pool stays within 42GB (24.1 Phase 2)."""
    arbiter, engine, _ = make_arbiter()
    arbiter.enter(mode, family=family)
    assert arbiter.mode is mode
    arbiter.enter(Mode.L)
    assert engine.loaded == {"conv", "embed"}
    assert arbiter.history[-2:] == [(Mode.L, mode), (mode, Mode.L)]
    assert engine.peak_bytes <= POOL_BYTES


def test_mode_s_keeps_a_converse_model_for_owner_chat() -> None:
    """When the resident set does not fit beside the specialist, S loads the fallback (8.5)."""
    arbiter, engine, _ = make_arbiter()
    arbiter.enter(Mode.S, family=Family.CODE)
    assert engine.loaded == {"coder", "embed", "small"}
    assert arbiter.serving_model(Family.CODE) == "coder"
    assert arbiter.serving_model(Family.CONVERSE) == "small"
    assert arbiter.serving_model(Family.REASON) is None


def test_mode_s_keeps_the_resident_set_when_it_fits() -> None:
    """A small specialist joins the resident set instead of replacing it."""
    arbiter, engine, _ = make_arbiter()
    arbiter.enter(Mode.S, family=Family.VISION)
    assert engine.loaded == {"conv", "embed", "gemma"}
    assert arbiter.serving_model(Family.CONVERSE) == "conv"


def test_converse_capable_specialist_serves_chat_in_mode_s() -> None:
    """A specialist that passed the CONVERSE gates answers the Owner in mode S (8.5)."""
    arbiter, _, _ = make_arbiter(settings=ArbiterSettings(converse_capable=frozenset({"coder"})))
    arbiter.enter(Mode.S, family=Family.CODE)
    assert arbiter.serving_model(Family.CONVERSE) == "coder"


def test_mode_b_is_exclusive() -> None:
    """A selector run holds one candidate and nothing else."""
    arbiter, engine, _ = make_arbiter()
    arbiter.enter(Mode.B, candidate="gemma")
    assert engine.loaded == {"gemma"}
    with pytest.raises(SwitchRefused):
        arbiter.enter(Mode.B, candidate="unknown")


def test_switch_cap_holds_but_return_to_l_never_refused() -> None:
    """At most two switches an hour by default; L and F always allowed (8.5)."""
    arbiter, _, clock = make_arbiter()
    arbiter.enter(Mode.S, family=Family.CODE)
    arbiter.enter(Mode.L)
    arbiter.enter(Mode.I)
    arbiter.enter(Mode.L)
    with pytest.raises(SwitchRefused, match="switch cap"):
        arbiter.enter(Mode.S, family=Family.CODE)
    arbiter.enter(Mode.F)
    arbiter.enter(Mode.L)
    clock.now += 3601
    arbiter.enter(Mode.S, family=Family.CODE)
    assert arbiter.mode is Mode.S


def test_switch_cap_setting_has_a_hard_limit() -> None:
    """The setting cannot pass the policy.yaml hard limit of 6."""
    with pytest.raises(ValueError, match="1 to 6"):
        ArbiterSettings(max_switches_per_hour=7)


def test_owner_wait_ends_the_batch_window() -> None:
    """Past interactive_max_wait_s the arbiter returns to mode L (8.5)."""
    arbiter, _, _ = make_arbiter()
    arbiter.enter(Mode.S, family=Family.CODE)
    assert not arbiter.owner_waiting(30)
    assert arbiter.owner_waiting(181)
    assert arbiter.mode is Mode.L


def test_a_set_over_the_pool_is_refused() -> None:
    """A mode whose set would pass 42GB is refused before anything unloads."""
    lock = make_lock()
    big = dataclasses.replace(lock.catalog["coder"], size_gb=40.0)
    arbiter, engine, _ = make_arbiter()
    arbiter.lock.catalog["coder"] = big
    with pytest.raises(SwitchRefused, match="42GB"):
        arbiter.enter(Mode.S, family=Family.CODE)
    assert arbiter.mode is Mode.L
    assert engine.loaded == {"conv", "embed"}


def test_wired_limit_check_is_recorded() -> None:
    """Below 43GB the boot job must set iogpu.wired_limit_mb=44032 (8.4)."""
    arbiter, _, _ = make_arbiter()
    assert arbiter.wired_limit_check()["needed"] is False
    low = make_engine()
    low.working_set = 40 * GB
    arbiter, _, _ = make_arbiter(low)
    assert arbiter.wired_limit_check() == {
        "working_set_bytes": 40 * GB,
        "needed": True,
        "wired_limit_mb": 44032,
    }
