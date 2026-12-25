"""Tests for the integrator's Atlas-check in ``_review_snapshot`` (ad11).

Verifies that ``_review_snapshot`` drops directed-atlas tasks without an
approved verdict matching their sha, while leaving non-directed tasks alone.
"""

import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))  # integrator imports its siblings by name


def _load(name: str) -> ModuleType:
    """Load ``scripts/local-coder/<name>.py`` by path."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(f"factory_{name}", LOCAL_CODER / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


integrator = _load("integrator")
directed = _load("directed")

READY_FIELDS = ("id", "title", "branch", "sha", "risk")


def _make_row(
    id_: str,
    title: str = "t",
    branch: str | None = None,
    sha: str = "a" * 40,
    risk: str = "R0",
    state: str = "review",
    review: str = "approve",
    **extra: object,
) -> dict:
    """Build a status row with all READY_FIELDS."""
    if branch is None:
        branch = f"local/{id_}"
    row: dict = {f: ((f == "id" and id_) or "") for f in READY_FIELDS}
    row["id"] = id_
    row["title"] = title
    row["branch"] = branch
    row["sha"] = sha
    row["risk"] = risk
    row["state"] = state
    row["review"] = review
    row.update(extra)
    return row


def _write_status(path: Path, rows: list[dict]) -> None:
    """Write a status.json envelope."""
    path.write_text(json.dumps({"tasks": rows}, indent=2))


def _write_verdicts(path: Path, lines: list[str]) -> None:
    """Write a frontier-reviews.jsonl file."""
    path.write_text("\n".join(lines))


class TestAtlasVerdictCheck:
    """Atlas-directed tasks without a matching approved verdict are dropped."""

    def test_ob2_without_verdict_file(self, tmp_path: Path) -> None:
        """A non-directed task ``ob2`` comes through without a verdict file."""
        rows = [_make_row("ob2")]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"ob2"}

    def test_atlas_dropped_no_file(self, tmp_path: Path) -> None:
        """``atlas-1-note`` is dropped without the verdict file."""
        rows = [_make_row("atlas-1-note")]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_atlas_dropped_verdict_fix(self, tmp_path: Path) -> None:
        """``atlas-1-note`` is dropped when the verdict is ``fix``."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [json.dumps({"id": "atlas-1-note", "verdict": "fix"})],
        )
        rows = [_make_row("atlas-1-note")]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_atlas_dropped_wrong_sha(self, tmp_path: Path) -> None:
        """``atlas-1-note`` is dropped when the sha does not match."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [json.dumps({"id": "atlas-1-note", "verdict": "as_is", "sha": "b" * 40})],
        )
        rows = [_make_row("atlas-1-note", sha="a" * 40)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_atlas_dropped_reviewer_local(self, tmp_path: Path) -> None:
        """``atlas-1-note`` is dropped when the reviewer is ``local``."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": "a" * 40,
                        "reviewer": "local",
                    }
                )
            ],
        )
        rows = [_make_row("atlas-1-note", sha="a" * 40)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_atlas_comes_through_approved(self, tmp_path: Path) -> None:
        """``atlas-1-note`` comes through with ``as_is`` by ``claude`` for its sha."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": "a" * 40,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [_make_row("atlas-1-note", sha="a" * 40)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"atlas-1-note"}

    def test_p2_dropped_via_replaced_by(self, tmp_path: Path) -> None:
        """A task ``p2`` listed in the ``replaced_by`` of ``atlas-1-1c`` is dropped."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-1c",
                        "verdict": "as_is",
                        "sha": "d" * 40,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [
            _make_row("atlas-1-1c", sha="d" * 40, replaced_by=["p2"]),
            _make_row("p2", sha="c" * 40),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"atlas-1-1c"}

    def test_fx_dropped_from_atlas(self, tmp_path: Path) -> None:
        """A task ``fx`` with ``from_atlas`` true is dropped."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "fx",
                        "verdict": "fix",
                        "sha": "e" * 40,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [_make_row("fx", sha="e" * 40, from_atlas=True)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_broken_verdict_line_still_passes_ob2(self, tmp_path: Path) -> None:
        """A broken line in the verdict file doesn't stop ``ob2``."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            ["not json at all", json.dumps({"id": "ob2", "verdict": "as_is"})],
        )
        rows = [_make_row("ob2")]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"ob2"}

    def test_broken_verdict_line_drops_directed(self, tmp_path: Path) -> None:
        """A broken line in the verdict file doesn't let directed tasks through."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            ["not json at all"],
        )
        rows = [_make_row("atlas-1-note")]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_malformed_approved_row_raises(self, tmp_path: Path) -> None:
        """A malformed approved row still raises ValueError."""
        rows = [_make_row("ob1", sha="bad-sha")]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        with pytest.raises(ValueError):
            integrator._review_snapshot(status_path)
