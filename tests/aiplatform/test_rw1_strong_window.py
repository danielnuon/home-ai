"""Strong-window tests: mode S for REVIEW loads the reviewer model (spec 8.3, 8.10)."""

import json
from pathlib import Path

import pytest

from aiplatform.inference.arbiter import Arbiter, Mode
from aiplatform.inference.families import GB, POOL_BYTES, Family
from aiplatform.inference.lock import Assignment, kv_bytes
from tests.aiplatform.inference_world import make_engine, make_lock


def _make_review_lock():
    """A lock like the real plan: CODE and REVIEW both use ``coder``, which is not resident."""
    lock = make_lock()
    lock.assignments[Family.CODE] = Assignment("conv")
    lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder")
    return lock


def test_mode_s_review_holds_coder_embed_small():
    """Mode S for REVIEW holds {coder, embed, small}, and the engine's loaded equals it."""
    lock = _make_review_lock()
    engine = make_engine()
    arbiter = Arbiter(lock, engine)
    arbiter.start()
    assert arbiter.mode is Mode.L
    assert arbiter.state.loaded == {"conv", "embed"}
    assert engine.loaded == {"conv", "embed"}

    arbiter.enter(Mode.S, family=Family.REVIEW)
    assert arbiter.mode is Mode.S
    assert arbiter.state.loaded == {"coder", "embed", "small"}
    assert engine.loaded == {"coder", "embed", "small"}


def test_mode_s_vision_without_strong_model():
    """Mode S for a family without a strong model loads that family's model."""
    lock = _make_review_lock()
    # VISION uses gemma with no strong_model
    engine = make_engine()
    arbiter = Arbiter(lock, engine)
    arbiter.start()

    arbiter.enter(Mode.S, family=Family.VISION)
    assert arbiter.mode is Mode.S
    # VISION has no strong_model, so it uses its model (gemma)
    # resident_set is ["conv", "embed"], and {gemma, embed, conv} fits in pool
    assert arbiter.state.loaded == {"gemma", "embed", "conv"}
    assert engine.loaded == {"gemma", "embed", "conv"}


def test_back_to_l():
    """Back to L: {conv, embed}."""
    lock = _make_review_lock()
    engine = make_engine()
    arbiter = Arbiter(lock, engine)
    arbiter.start()

    arbiter.enter(Mode.S, family=Family.REVIEW)
    assert arbiter.state.loaded == {"coder", "embed", "small"}

    arbiter.enter(Mode.L)
    assert arbiter.mode is Mode.L
    assert arbiter.state.loaded == {"conv", "embed"}
    assert engine.loaded == {"conv", "embed"}


def test_kv_bytes_counts_a_strong_model():
    """kv_bytes(lock, 'coder') is the REVIEW context times the per-token bytes."""
    lock = _make_review_lock()
    lock.assignments[Family.REVIEW] = Assignment(
        "conv", strong_model="coder", context_target=50_000
    )
    assert lock.context_for(Family.REVIEW) == 50_000
    for fam, a in lock.assignments.items():
        if fam is not Family.REVIEW:
            assert a.context_target != 50_000
    coder_kv = kv_bytes(lock, "coder")
    expected = 50_000 * lock.catalog["coder"].kv_bytes_per_token
    assert coder_kv == expected
    assert coder_kv > 0


def test_kv_bytes_of_a_model_nobody_uses():
    """A model nobody uses returns 0; a nonexistent model raises KeyError."""
    lock = _make_review_lock()
    assert "small" in lock.catalog
    assert kv_bytes(lock, "small") == 0
    with pytest.raises(KeyError):
        kv_bytes(lock, "nonexistent")


def test_load_failure_preserves_state():
    """The engine's load raising MemoryError for coder raises.

    state.loaded equals the engine's loaded and lacks coder;
    enter(Mode.L) then works and both hold {conv, embed}.
    """
    lock = _make_review_lock()

    def failing_load(name, weights):
        if name == "coder":
            raise MemoryError("out of memory")
        engine.loaded.add(name)

    engine = make_engine()
    engine.load = failing_load
    arbiter = Arbiter(lock, engine)
    arbiter.start()

    assert arbiter.state.loaded == {"conv", "embed"}
    assert engine.loaded == {"conv", "embed"}

    with pytest.raises(MemoryError):
        arbiter.enter(Mode.S, family=Family.REVIEW)

    # state.loaded should match engine.loaded and lack coder
    assert arbiter.state.loaded == engine.loaded
    assert "coder" not in arbiter.state.loaded
    assert "coder" not in engine.loaded

    # Back to L should work
    arbiter.enter(Mode.L)
    assert arbiter.state.loaded == {"conv", "embed"}
    assert engine.loaded == {"conv", "embed"}


def test_real_plan_fits_in_pool():
    """Read config/models.plan.json and assert the plan fits in the pool.

    The 27B, the embedding model and the fallback, plus 65536 tokens of the
    27B's kv_bytes_per_token and PROMPT_CACHE_BYTES, are under POOL_BYTES.
    """
    plan_path = Path("config/models.plan.json")
    with open(plan_path) as f:
        plan = json.load(f)

    catalog = plan["catalog"]
    assignments = plan["assignments"]

    # REVIEW's strong_model is the 27B
    strong_model = assignments["REVIEW"]["strong_model"]
    strong_size_gb = catalog[strong_model]["size_gb"]
    strong_kv_per_token = catalog[strong_model]["kv_bytes_per_token"]

    # Embedding model
    embed_model = assignments["EMBED"]["model"]
    embed_size_gb = catalog[embed_model]["size_gb"]

    # Fallback
    fallback = plan["fallback"]
    fallback_size_gb = catalog[fallback]["size_gb"]

    prompt_cache = 4 * GB

    # 65536 tokens of the 27B's kv_bytes_per_token
    kv_budget = 65536 * strong_kv_per_token

    total = (
        strong_size_gb * GB + embed_size_gb * GB + fallback_size_gb * GB + kv_budget + prompt_cache
    )

    assert total < POOL_BYTES, (
        f"real plan total {total / GB:.1f}GB exceeds pool {POOL_BYTES / GB}GB"
    )
