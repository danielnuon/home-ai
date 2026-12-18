"""Tests for scripts/local-coder/occupancy.py eligible and sample functions."""

import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "occupancy.py"
_SPEC = importlib.util.spec_from_file_location("occupancy_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
occ = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(occ)

eligible = occ.eligible
sample = occ.sample


def test_eligible_code_public_allowed() -> None:
    """A code job with public data_class and burst allowed is eligible."""
    assert eligible({"job": "code", "data_class": "public", "burst": "allowed"}) is True


def test_eligible_defaults_apply() -> None:
    """A task with no job or data_class keys but burst allowed is eligible via defaults."""
    assert eligible({"burst": "allowed"}) is True


def test_eligible_burst_missing() -> None:
    """Missing burst makes a task not eligible."""
    assert eligible({"job": "code", "data_class": "public"}) is False


def test_eligible_burst_denied() -> None:
    """Burst denied makes a task not eligible."""
    assert eligible({"job": "code", "data_class": "public", "burst": "denied"}) is False


def test_eligible_burst_true() -> None:
    """Burst True (not the string 'allowed') makes a task not eligible."""
    assert eligible({"job": "code", "data_class": "public", "burst": True}) is False


def test_eligible_burst_allowed_capitalized() -> None:
    """Burst 'Allowed' (capitalized) makes a task not eligible."""
    assert eligible({"job": "code", "data_class": "public", "burst": "Allowed"}) is False


def test_eligible_internal_data_class() -> None:
    """data_class internal is not eligible."""
    assert eligible({"job": "code", "data_class": "internal", "burst": "allowed"}) is False


def test_eligible_restricted_data_class() -> None:
    """data_class restricted is not eligible."""
    assert eligible({"job": "code", "data_class": "restricted", "burst": "allowed"}) is False


def test_eligible_unknown_data_class() -> None:
    """data_class unknown is not eligible."""
    assert eligible({"job": "code", "data_class": "unknown", "burst": "allowed"}) is False


def test_eligible_draft_job() -> None:
    """Job draft is not eligible."""
    assert eligible({"job": "draft", "data_class": "public", "burst": "allowed"}) is False


def test_sample_basic() -> None:
    """Sample with one eligible and one other task returns correct counts."""
    eligible_task = {"job": "code", "data_class": "public", "burst": "allowed"}
    other_task = {"job": "code", "data_class": "internal", "burst": "allowed"}
    result = sample("2026-12-18T10:00:00+00:00", 2, [eligible_task, other_task])
    assert result == {"time": "2026-12-18T10:00:00+00:00", "running": 2, "ready": 2, "eligible": 1}


def test_sample_generator_ready() -> None:
    """Sample with a generator for ready counts it correctly."""
    eligible_task = {"job": "code", "data_class": "public", "burst": "allowed"}
    other_task = {"job": "code", "data_class": "public", "burst": "denied"}
    gen = (t for t in [eligible_task, other_task])
    result = sample("2026-12-18T10:00:00+00:00", 0, gen)
    assert result == {"time": "2026-12-18T10:00:00+00:00", "running": 0, "ready": 2, "eligible": 1}


def test_sample_no_ready_tasks() -> None:
    """Sample with no ready tasks gives ready 0 and eligible 0."""
    result = sample("2026-12-18T10:00:00+00:00", 0, [])
    assert result == {"time": "2026-12-18T10:00:00+00:00", "running": 0, "ready": 0, "eligible": 0}
