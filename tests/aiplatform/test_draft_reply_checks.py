"""Tests for _draft_note validation and draft_attempt error handling."""

import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tests.aiplatform.test_local_queue_draft_jobs import make, tq

FAKE_MARKER = "SECRET_MODEL_OUTPUT_12345"

good = {"ok": True, "draft": "drafts/2026-01-02-draft-a.md", "cls": "internal"}


class TestDraftNote:
    """Tests for _draft_note validation logic."""

    def test_good_reply(self) -> None:
        """A valid reply returns the expected note string."""
        result = tq._draft_note(json.dumps(good), 0, "internal")
        assert result == "draft internal/drafts/2026-01-02-draft-a.md"

    def test_exit_status_1(self) -> None:
        """Non-zero exit status raises AttemptFailed."""
        with pytest.raises(tq.AttemptFailed):
            tq._draft_note(json.dumps(good), 1, "internal")

    def test_ok_is_1(self) -> None:
        """Ok as 1 (not True) raises AttemptFailed."""
        bad = dict(good, ok=1)
        with pytest.raises(tq.AttemptFailed):
            tq._draft_note(json.dumps(bad), 0, "internal")

    def test_no_draft(self) -> None:
        """Missing draft key raises AttemptFailed."""
        bad = dict(good)
        del bad["draft"]
        with pytest.raises(tq.AttemptFailed):
            tq._draft_note(json.dumps(bad), 0, "internal")

    def test_no_cls(self) -> None:
        """Missing cls key raises AttemptFailed."""
        bad = dict(good)
        del bad["cls"]
        with pytest.raises(tq.AttemptFailed):
            tq._draft_note(json.dumps(bad), 0, "internal")

    def test_cls_public(self) -> None:
        """Cls 'public' when data_class is 'internal' raises AttemptFailed."""
        bad = dict(good, cls="public")
        with pytest.raises(tq.AttemptFailed):
            tq._draft_note(json.dumps(bad), 0, "internal")

    def test_invalid_draft_paths(self) -> None:
        """Invalid draft paths raise AttemptFailed."""
        for draft in ("../x.md", "drafts/../x.md", "/drafts/x.md", "drafts/x.md\n", 5):
            bad = dict(good, draft=draft)
            with pytest.raises(tq.AttemptFailed):
                tq._draft_note(json.dumps(bad), 0, "internal")

    def test_empty_stdout(self) -> None:
        """Empty stdout raises AttemptFailed."""
        with pytest.raises(tq.AttemptFailed):
            tq._draft_note("", 0, "internal")

    def test_json_array(self) -> None:
        """JSON array (not dict) raises AttemptFailed."""
        with pytest.raises(tq.AttemptFailed):
            tq._draft_note("[]", 0, "internal")

    def test_not_json(self) -> None:
        """Non-JSON string raises AttemptFailed."""
        with pytest.raises(tq.AttemptFailed):
            tq._draft_note("not json", 0, "internal")

    def test_two_json_objects(self) -> None:
        """Two JSON objects on two lines raises AttemptFailed."""
        with pytest.raises(tq.AttemptFailed):
            tq._draft_note(json.dumps(good) + "\n" + json.dumps(good), 0, "internal")

    def test_note_before_json(self) -> None:
        """Text before JSON raises AttemptFailed."""
        with pytest.raises(tq.AttemptFailed):
            tq._draft_note("note\n" + json.dumps(good), 0, "internal")


class TestDraftAttemptErrorHandling:
    """Tests for draft_attempt error handling with shim and subprocess."""

    def test_failed_reply_no_marker_leak(self, tmp_path: Path) -> None:
        """Failed reply with error marker: marker not in exception or files."""
        q = make(tmp_path, a="data_class: internal\njob: draft\n")
        task = q.load("a")
        log = tmp_path / "log"

        terminate_calls: list[int] = []
        fake_p = MagicMock()
        fake_p.terminate = MagicMock(side_effect=lambda: terminate_calls.append(1))
        fake_p.poll = MagicMock(return_value=None)

        failed_reply = {
            "ok": False,
            "error": FAKE_MARKER,
            "draft": "drafts/2026-01-02-draft-a.md",
            "cls": "internal",
        }

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
            unittest.mock.patch.object(
                tq.shim, "start_shim", return_value=(fake_p, "test-key", 12345)
            ) as mock_start,
            unittest.mock.patch.object(
                tq.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(
                    args=[],
                    returncode=1,
                    stdout=json.dumps(failed_reply),
                    stderr=FAKE_MARKER,
                ),
            ),
            pytest.raises(tq.AttemptFailed) as exc_info,
        ):
            tq.draft_attempt(task, q, log)

        assert "the worker shim did not start" not in str(exc_info.value)
        assert FAKE_MARKER not in str(exc_info.value)

        # Check no file under tmp_path contains the marker
        for p in tmp_path.rglob("*"):
            if p.is_file():
                content = p.read_text()
                assert FAKE_MARKER not in content

        assert fake_p.terminate.called
        assert mock_start.call_count == 1
        mock_start.assert_called_once_with(Path(os.devnull))

    def test_good_stdout_with_marker_stderr(self, tmp_path: Path) -> None:
        """Good stdout with marker on stderr: succeeds, no marker leak."""
        q = make(tmp_path, a="data_class: internal\njob: draft\n")
        task = q.load("a")
        log = tmp_path / "log"

        terminate_calls: list[int] = []
        fake_p = MagicMock()
        fake_p.terminate = MagicMock(side_effect=lambda: terminate_calls.append(1))
        fake_p.poll = MagicMock(return_value=None)

        with (
            unittest.mock.patch.object(tq.shim, "worker_up", return_value=True),
            unittest.mock.patch.object(
                tq.shim, "start_shim", return_value=(fake_p, "test-key", 12345)
            ) as mock_start,
            unittest.mock.patch.object(
                tq.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(
                    args=[],
                    returncode=0,
                    stdout=json.dumps(good),
                    stderr=FAKE_MARKER,
                ),
            ),
        ):
            result = tq.draft_attempt(task, q, log)

        assert result["ok"] is True
        assert result["branch"] is None
        assert result["note"] == "draft internal/drafts/2026-01-02-draft-a.md"

        # Check no file under tmp_path contains the marker
        for p in tmp_path.rglob("*"):
            if p.is_file():
                content = p.read_text()
                assert FAKE_MARKER not in content

        assert fake_p.terminate.called
        assert mock_start.call_count == 1
        mock_start.assert_called_once_with(Path(os.devnull))
