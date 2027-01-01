"""Tests for precise verdict binding in ``_review_snapshot`` (ad11).

Verifies that only a matching 40-hex SHA with reviewer codex or claude
and verdict as_is passes an Atlas-directed task, while every other
variation blocks it.
"""

import json
import sys
from pathlib import Path
from types import ModuleType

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

VALID_SHA = "a" * 40
VALID_SHA_2 = "b" * 40


def _make_row(
    id_: str,
    title: str = "t",
    branch: str | None = None,
    sha: str = VALID_SHA,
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


class TestAtlasVerdictBinding:
    """Atlas-directed tasks pass only with exact SHA + approved reviewer."""

    def test_codex_as_is_passes(self, tmp_path: Path) -> None:
        """A 40-hex SHA with reviewer codex and verdict as_is passes."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "codex",
                    }
                )
            ],
        )
        rows = [_make_row("atlas-1-note", sha=VALID_SHA)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"atlas-1-note"}

    def test_claude_as_is_passes(self, tmp_path: Path) -> None:
        """A 40-hex SHA with reviewer claude and verdict as_is passes."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [_make_row("atlas-1-note", sha=VALID_SHA)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"atlas-1-note"}

    def test_different_sha_blocks(self, tmp_path: Path) -> None:
        """A different 40-character SHA blocks the Atlas task."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": VALID_SHA_2,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [_make_row("atlas-1-note", sha=VALID_SHA)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_verdict_fix_blocks(self, tmp_path: Path) -> None:
        """A fix verdict blocks the Atlas task even with correct SHA and reviewer."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "fix",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [_make_row("atlas-1-note", sha=VALID_SHA)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_reviewer_local_blocks(self, tmp_path: Path) -> None:
        """Reviewer local blocks the Atlas task even with correct SHA and verdict."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "local",
                    }
                )
            ],
        )
        rows = [_make_row("atlas-1-note", sha=VALID_SHA)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_no_sha_blocks(self, tmp_path: Path) -> None:
        """Missing sha blocks the Atlas task even with correct verdict and reviewer."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [_make_row("atlas-1-note", sha=VALID_SHA)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_no_reviewer_blocks(self, tmp_path: Path) -> None:
        """Missing reviewer blocks the Atlas task even with correct SHA and verdict."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                    }
                )
            ],
        )
        rows = [_make_row("atlas-1-note", sha=VALID_SHA)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_malformed_sha_blocks(self, tmp_path: Path) -> None:
        """A malformed SHA blocks the Atlas task even with correct verdict and reviewer."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": "not-a-sha",
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [_make_row("atlas-1-note", sha=VALID_SHA)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_ordinary_task_passes(self, tmp_path: Path) -> None:
        """An ordinary non-directed task still passes when the Atlas task is blocked."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "fix",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [
            _make_row("atlas-1-note", sha=VALID_SHA),
            _make_row("ob2"),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"ob2"}

    def test_last_valid_decision_wins(self, tmp_path: Path) -> None:
        """Two approvals of the same task: the last valid decision passes."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                ),
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "codex",
                    }
                ),
            ],
        )
        rows = [_make_row("atlas-1-note", sha=VALID_SHA)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"atlas-1-note"}

    def test_later_unreadable_lines(self, tmp_path: Path) -> None:
        """An unidentified damaged record withholds Atlas authorizations."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                ),
                "not json at all",
            ],
        )
        rows = [_make_row("atlas-1-note", sha=VALID_SHA)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == set()
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                ),
            ],
        )
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"atlas-1-note"}

    def test_from_atlas_non_prefixed_id(self, tmp_path: Path) -> None:
        """A task with from_atlas true but non-prefixed id is still checked."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "my-task",
                        "verdict": "fix",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [_make_row("my-task", sha=VALID_SHA, from_atlas=True)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_dependency_on_unmerged_atlas_task(self, tmp_path: Path) -> None:
        """A child depends on a merged (done) atlas parent: child passes when parent is done."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-parent",
                        "verdict": "fix",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [
            _make_row("atlas-parent", sha=VALID_SHA, state="done"),
            _make_row("child-task", sha=VALID_SHA, depends_on=["atlas-parent"]),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"child-task"}

    def test_as_is_then_fix_blocks(self, tmp_path: Path) -> None:
        """A valid as_is followed by a valid fix of the same SHA by Codex yields []."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "codex",
                    }
                ),
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "fix",
                        "sha": VALID_SHA,
                        "reviewer": "codex",
                    }
                ),
            ],
        )
        rows = [_make_row("atlas-1-note", sha=VALID_SHA)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_fix_then_as_is_passes(self, tmp_path: Path) -> None:
        """A valid fix followed by a valid as_is of the same SHA by Claude passes."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "fix",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                ),
                json.dumps(
                    {
                        "id": "atlas-1-note",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                ),
            ],
        )
        rows = [_make_row("atlas-1-note", sha=VALID_SHA)]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"atlas-1-note"}

    def test_child_blocked_parent_review_no_approval(self, tmp_path: Path) -> None:
        """An approved child depending on atlas-parent with review=None is blocked."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-parent",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [
            _make_row("atlas-parent", sha=VALID_SHA, state="review", review=None),
            _make_row("child-task", sha=VALID_SHA, depends_on=["atlas-parent"]),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_child_blocked_parent_has_verdict_child_none(self, tmp_path: Path) -> None:
        """A child with no verdict is blocked when its parent has the correct verdict."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-parent",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [
            _make_row("atlas-parent", sha=VALID_SHA),
            _make_row("child-task", sha=VALID_SHA, depends_on=["atlas-parent"]),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"atlas-parent"}

    def test_child_passes_with_own_verdict(self, tmp_path: Path) -> None:
        """A child is allowed when it has its own correct verdict."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-parent",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                ),
                json.dumps(
                    {
                        "id": "child-task",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "codex",
                    }
                ),
            ],
        )
        rows = [
            _make_row("atlas-parent", sha=VALID_SHA),
            _make_row("child-task", sha=VALID_SHA, depends_on=["atlas-parent"]),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"atlas-parent", "child-task"}

    def test_split_origin_blocked_via_replaced_by(self, tmp_path: Path) -> None:
        """A child depending on a superseded parent via replaced_by is blocked."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "atlas-parent",
                        "verdict": "as_is",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [
            _make_row("atlas-parent", sha=VALID_SHA, state="superseded", replaced_by=["atlas-new"]),
            _make_row("child-task", sha=VALID_SHA, depends_on=["atlas-parent"]),
        ]
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []

    def test_work_item_atlas_blocked(self, tmp_path: Path) -> None:
        """A task with work_item starting atlas- is blocked without correct verdict."""
        verdicts_path = tmp_path / "frontier-reviews.jsonl"
        _write_verdicts(
            verdicts_path,
            [
                json.dumps(
                    {
                        "id": "my-task",
                        "verdict": "fix",
                        "sha": VALID_SHA,
                        "reviewer": "claude",
                    }
                )
            ],
        )
        rows = [_make_row("my-task", sha=VALID_SHA, work_item="atlas-something")]
        rows[0]["local_review"] = {
            "sha": VALID_SHA,
            "verdict": "approve",
            "blocks": False,
            "findings": [],
            "probes": 0,
        }
        status_path = tmp_path / "status.json"
        _write_status(status_path, rows)
        result = integrator._review_snapshot(status_path)
        assert result == []
