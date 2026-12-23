"""Tests for _check_draft_spec identity check in draft_attempt."""

from pathlib import Path
from unittest.mock import patch

import pytest

from tests.aiplatform.test_local_queue_draft_jobs import make, tq

AttemptFailed = tq.AttemptFailed


def _make_task_queue(tmp_path: Path, extra: str = "job: draft\n") -> tuple:
    """Create a queue with one task and return (queue, task_id, task_record)."""
    q = make(tmp_path, a=f"job: draft\n{extra}")
    task_id = "a"
    task = q.load(task_id)
    return q, task_id, task


class TestCheckDraftSpecTampered:
    """Each key rewritten to 'tampered' should raise AttemptFailed with final=True."""

    @pytest.mark.parametrize("key", ["id", "job", "persona", "data_class"])
    def test_tampered_key(self, tmp_path: Path, key: str) -> None:
        """Test that tampering a key in the spec file raises AttemptFailed."""
        q, task_id, task = _make_task_queue(tmp_path, "job: draft\n")
        spec_path = q.root / "tasks" / f"{task_id}.md"
        text = spec_path.read_text()
        # Rewrite the value for the given key to "tampered"
        lines = text.splitlines()
        new_lines = []
        for line in lines:
            if line.startswith(f"{key}:"):
                new_lines.append(f"{key}: tampered")
            else:
                new_lines.append(line)
        spec_path.write_text("\n".join(new_lines) + "\n")

        with patch.object(tq.shim, "worker_up", return_value=False):
            with pytest.raises(AttemptFailed) as exc_info:
                tq.draft_attempt(task, q, tmp_path / "log.txt")
            assert exc_info.value.final is True
            assert key in str(exc_info.value)
            assert "tampered" not in str(exc_info.value)

    def test_deleted_file(self, tmp_path: Path) -> None:
        """Test that a deleted spec file raises AttemptFailed."""
        q, task_id, task = _make_task_queue(tmp_path, "job: draft\n")
        spec_path = q.root / "tasks" / f"{task_id}.md"
        spec_path.unlink()

        with patch.object(tq.shim, "worker_up", return_value=False):
            with pytest.raises(AttemptFailed) as exc_info:
                tq.draft_attempt(task, q, tmp_path / "log.txt")
            assert exc_info.value.final is True
            assert "the saved job spec can't be read" in str(exc_info.value)

    def test_unknown_job(self, tmp_path: Path) -> None:
        """Test that an unknown job kind raises AttemptFailed."""
        q, _task_id, task = _make_task_queue(tmp_path, "job: queue-unknown\n")

        with patch.object(tq.shim, "worker_up", return_value=False):
            with pytest.raises(AttemptFailed) as exc_info:
                tq.draft_attempt(task, q, tmp_path / "log.txt")
            assert exc_info.value.final is True
            assert "unknown job kind" in str(exc_info.value)


class TestCheckDraftSpecValid:
    """Unchanged files for draft, triage, summarize should pass the check."""

    @pytest.mark.parametrize("job", ["draft", "triage", "summarize"])
    def test_valid_job(self, tmp_path: Path, job: str) -> None:
        """Test that valid jobs pass the spec check and call worker_up."""
        q, _task_id, task = _make_task_queue(tmp_path, f"job: {job}\n")

        worker_up_calls: list = []

        def fake_worker_up() -> bool:
            worker_up_calls.append(True)
            return False

        with patch.object(tq.shim, "worker_up", side_effect=fake_worker_up):
            with pytest.raises(AttemptFailed) as exc_info:
                tq.draft_attempt(task, q, tmp_path / "log.txt")
            # The check passed (no exception from _check_draft_spec),
            # but worker_up returned False so AttemptFailed is infra=True
            assert exc_info.value.infra is True
            assert len(worker_up_calls) == 1
