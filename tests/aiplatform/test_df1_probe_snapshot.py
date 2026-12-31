"""Tests for _review_snapshot probe and work_item validation.

Verify that an unverified probe cannot reach the integrator via a stale status file.
"""

import json
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import importlib.util

spec = importlib.util.spec_from_file_location("integrator", LOCAL_CODER / "integrator.py")
integrator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(integrator)

VALID_SHA = "a" * 40
OTHER_SHA = "b" * 40


def _write_status(tmp_path: Path, rows: list[dict]) -> Path:
    """Write *rows* as a status.json envelope and return the path."""
    status = {"tasks": rows}
    path = tmp_path / "status.json"
    path.write_text(json.dumps(status), encoding="utf-8")
    return path


def _base_row(work_item: str | None = None, local_review: dict | None = None) -> dict:
    """Return a minimal review row; add work_item and local_review when given."""
    row: dict = {
        "id": "t1",
        "title": "Test",
        "branch": "local/t1",
        "sha": VALID_SHA,
        "risk": "R0",
        "state": "review",
        "review": "approve",
    }
    if work_item is not None:
        row["work_item"] = work_item
    if local_review is not None:
        row["local_review"] = local_review
    return row


def test_work_item_without_local_review_raises(tmp_path: Path) -> None:
    """A real work item without local_review mapping is refused."""
    row = _base_row(work_item="idea-1")
    path = _write_status(tmp_path, [row])
    with pytest.raises(ValueError, match=r"^work item lacks a current passing review$"):
        integrator._review_snapshot(path)


def test_local_review_without_count_raises(tmp_path: Path) -> None:
    """A local_review mapping without a count field is refused."""
    lr = {"verdict": "approve", "blocks": False, "sha": VALID_SHA, "findings": [], "probes": 0}
    row = _base_row(work_item="idea-1", local_review=lr)
    del lr["probes"]
    path = _write_status(tmp_path, [row])
    with pytest.raises(ValueError, match=r"^work item lacks a current passing review$"):
        integrator._review_snapshot(path)


def test_stale_sha_in_local_review_raises(tmp_path: Path) -> None:
    """A local_review sha that does not match the branch head is refused."""
    lr = {
        "verdict": "approve",
        "blocks": False,
        "sha": OTHER_SHA,
        "findings": [],
        "probes": 0,
    }
    row = _base_row(work_item="idea-1", local_review=lr)
    path = _write_status(tmp_path, [row])
    with pytest.raises(ValueError, match=r"^work item lacks a current passing review$"):
        integrator._review_snapshot(path)


def test_blocks_true_raises(tmp_path: Path) -> None:
    """A local_review with blocks=True is refused."""
    lr = {
        "verdict": "approve",
        "blocks": True,
        "sha": VALID_SHA,
        "findings": [],
        "probes": 0,
    }
    row = _base_row(work_item="idea-1", local_review=lr)
    path = _write_status(tmp_path, [row])
    with pytest.raises(ValueError, match=r"^work item lacks a current passing review$"):
        integrator._review_snapshot(path)


def test_changes_verdict_raises(tmp_path: Path) -> None:
    """A local_review with verdict 'changes' is refused."""
    lr = {
        "verdict": "changes",
        "blocks": False,
        "sha": VALID_SHA,
        "findings": [],
        "probes": 0,
    }
    row = _base_row(work_item="idea-1", local_review=lr)
    path = _write_status(tmp_path, [row])
    with pytest.raises(ValueError, match=r"^work item lacks a current passing review$"):
        integrator._review_snapshot(path)


def test_probes_one_without_proof_raises(tmp_path: Path) -> None:
    """probes=1 without a passing probe_result proof is refused."""
    lr = {
        "verdict": "approve",
        "blocks": False,
        "sha": VALID_SHA,
        "findings": [],
        "probes": 1,
    }
    row = _base_row(work_item="idea-1", local_review=lr)
    path = _write_status(tmp_path, [row])
    with pytest.raises(ValueError, match=r"^work item lacks a current passing review$"):
        integrator._review_snapshot(path)


def test_probes_zero_works_without_proof(tmp_path: Path) -> None:
    """probes=0 works without any proof."""
    lr = {
        "verdict": "approve",
        "blocks": False,
        "sha": VALID_SHA,
        "findings": [],
        "probes": 0,
    }
    row = _base_row(work_item="idea-1", local_review=lr)
    path = _write_status(tmp_path, [row])
    result = integrator._review_snapshot(path)
    assert len(result) == 1
    assert result[0].id == "t1"


def test_valid_probe_proof(tmp_path: Path) -> None:
    """probes=1 with valid probe_result passes and returns t1."""
    lr = {
        "verdict": "approve",
        "blocks": False,
        "sha": VALID_SHA,
        "findings": [],
        "probes": 1,
        "probe_result": {"sha": VALID_SHA, "count": 1, "passed": True},
    }
    row = _base_row(work_item="idea-1", local_review=lr)
    path = _write_status(tmp_path, [row])
    result = integrator._review_snapshot(path)
    assert len(result) == 1
    assert result[0].id == "t1"


def test_mismatched_sha_in_proof_raises(tmp_path: Path) -> None:
    """A probe_result with mismatched sha is refused."""
    lr = {
        "verdict": "approve",
        "blocks": False,
        "sha": VALID_SHA,
        "findings": [],
        "probes": 1,
        "probe_result": {"sha": OTHER_SHA, "count": 1, "passed": True},
    }
    row = _base_row(work_item="idea-1", local_review=lr)
    path = _write_status(tmp_path, [row])
    with pytest.raises(ValueError, match=r"^work item lacks a current passing review$"):
        integrator._review_snapshot(path)


def test_failed_probe_result_raises(tmp_path: Path) -> None:
    """A probe_result with passed=False is refused."""
    lr = {
        "verdict": "approve",
        "blocks": False,
        "sha": VALID_SHA,
        "findings": [],
        "probes": 1,
        "probe_result": {"sha": VALID_SHA, "count": 1, "passed": False},
    }
    row = _base_row(work_item="idea-1", local_review=lr)
    path = _write_status(tmp_path, [row])
    with pytest.raises(ValueError, match=r"^work item lacks a current passing review$"):
        integrator._review_snapshot(path)


def test_boolean_count_in_proof_raises(tmp_path: Path) -> None:
    """A probe_result with a boolean count is refused."""
    lr = {
        "verdict": "approve",
        "blocks": False,
        "sha": VALID_SHA,
        "findings": [],
        "probes": 1,
        "probe_result": {"sha": VALID_SHA, "count": True, "passed": True},
    }
    row = _base_row(work_item="idea-1", local_review=lr)
    path = _write_status(tmp_path, [row])
    with pytest.raises(ValueError, match=r"^work item lacks a current passing review$"):
        integrator._review_snapshot(path)


def test_legacy_row_without_work_item_works(tmp_path: Path) -> None:
    """An unrelated legacy row without work_item or local_review retains old behavior."""
    row = {
        "id": "t1",
        "title": "Test",
        "branch": "local/t1",
        "sha": VALID_SHA,
        "risk": "R0",
        "state": "review",
        "review": "approve",
    }
    path = _write_status(tmp_path, [row])
    result = integrator._review_snapshot(path)
    assert len(result) == 1
    assert result[0].id == "t1"
