"""Regression test: replay a healthy ledger through the CLI with a fake client.

Verifies that a ledger with a prior merge entry is accepted, a new task is
processed end-to-end, and a second invocation with unchanged status is a no-op.
"""

import json
import sys
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_PATH))

_SPEC = __import__("importlib.util").util.spec_from_file_location(
    "integrator_under_test", _PATH / "integrator.py"
)
assert _SPEC is not None and _SPEC.loader is not None
ig = __import__("importlib.util").util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ig
_SPEC.loader.exec_module(ig)

GOOD_SHA = "a" * 40
GOOD_ROW = {
    "id": "t1",
    "title": "Test",
    "branch": "local/t1",
    "sha": GOOD_SHA,
    "risk": "R0",
    "state": "review",
    "review": "approve",
}


def _make_status_file(tmp_path: Path, data: list | dict) -> Path:
    """Write *data* as JSON to a status file in *tmp_path*."""
    status_file = tmp_path / "status.json"
    status_file.write_text(json.dumps(data))
    return status_file


def _make_patterns_file(tmp_path: Path, content: str) -> Path:
    """Write *content* to a patterns file in *tmp_path*."""
    patterns_file = tmp_path / "patterns.txt"
    patterns_file.write_text(content)
    return patterns_file


class TestLedgerReplay:
    """Replay a healthy ledger through the CLI with a fake GitHub client."""

    def test_healthy_ledger_replay(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """A ledger with a prior merge entry processes a new task and rejects replay."""
        # Build the prior ledger with one merge, a seeded list, and a prior PR entry.
        prior_merge = {
            "sha": "e" * 40,
            "item": "old-1",
            "risk": "R1",
            "owner_tapped": True,
            "escape": False,
            "reverted": False,
            "date": "2025-01-01",
        }
        ledger = {
            "version": 1,
            "merges": [prior_merge],
            "seeded": [True, False],
            "prs": {"old-1": 99},
        }
        ledger_path = tmp_path / "ledger.json"
        ledger_path.write_text(json.dumps(ledger))

        # Status envelope with the single good task.
        envelope = {"tasks": [GOOD_ROW]}
        status_file = _make_status_file(tmp_path, envelope)

        # Patterns config.
        _make_patterns_file(tmp_path, "config/**\n")

        # Build a fake GitHub client that satisfies every call the integrator makes.
        fake_gh = MagicMock()
        fake_gh.open_pr.return_value = 123
        fake_gh.pr_head.return_value = GOOD_ROW["sha"]
        fake_gh.pr_files.return_value = ["tests/example.py"]
        fake_gh.check_state.return_value = "success"
        fake_gh.merge.return_value = "f" * 40

        # Patch ig.GitHub to return our fake client.
        monkeypatch.setattr(ig, "GitHub", MagicMock(return_value=fake_gh))

        # Patch token_from_keychain to return an inert string.
        monkeypatch.setattr(
            sys.modules["github_client"],
            "token_from_keychain",
            MagicMock(return_value="inert-token"),
        )

        # Patch urllib_transport to raise if ever called.
        sentinel_transport = MagicMock(
            side_effect=RuntimeError("urllib_transport should not be called")
        )
        monkeypatch.setattr(sys.modules["github_client"], "urllib_transport", sentinel_transport)

        # First invocation: process the task.
        today = date.today()
        result = ig.main(
            [
                "--repo",
                "owner/repo",
                "--status",
                str(status_file),
                "--ledger",
                str(ledger_path),
                "--patterns",
                str(tmp_path / "patterns.txt"),
            ]
        )

        # Assert exactly one fake merge call on the expected head.
        fake_gh.merge.assert_called_once_with(123, GOOD_SHA)

        # Assert the CLI returned zero (no errors).
        assert result == 0

        # Assert the ledger was updated: original record preserved, and old
        # figures about the reviewer gone, because no results file backs them.
        updated_ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        assert updated_ledger["version"] == 1
        assert len(updated_ledger["merges"]) == 2
        assert updated_ledger["merges"][0] == prior_merge
        assert updated_ledger["seeded"] == []

        # Assert the appended merge has the expected fields.
        new_merge = updated_ledger["merges"][1]
        assert new_merge["sha"] == "f" * 40
        assert new_merge["item"] == "t1"
        assert new_merge["risk"] == "R0"
        assert new_merge["owner_tapped"] is False
        assert new_merge["reverted"] is False
        assert new_merge["escape"] is False
        assert new_merge["date"] == today.isoformat()

        # Assert the PR was recorded.
        assert updated_ledger["prs"]["t1"] == 123

        # Second invocation with unchanged status: no second PR, merge or ledger record.
        result2 = ig.main(
            [
                "--repo",
                "owner/repo",
                "--status",
                str(status_file),
                "--ledger",
                str(ledger_path),
                "--patterns",
                str(tmp_path / "patterns.txt"),
            ]
        )

        # The task is already in the ledger merges, so it should be held immediately.
        assert result2 == 0

        # No additional PR was opened.
        assert fake_gh.open_pr.call_count == 1

        # No additional merge was performed.
        assert fake_gh.merge.call_count == 1

        # Ledger is unchanged.
        final_ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        assert final_ledger == updated_ledger
