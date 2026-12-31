"""One synthetic pytest: first receipt per unattended pass with --watch-main."""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_PATH))

import integrator as ig


class FakeGitHub:
    """Tiny fake GitHub that returns PR 1 or 2 according to branch."""

    def __init__(self, branch: str) -> None:
        """Initialize the fake GitHub client.

        Args:
            branch: The branch name to determine the PR number.
        """
        self._branch = branch

    def check_state(self, sha: str, name: str = "ci") -> str:
        """Return green CI state."""
        return "success"

    def open_pr(self, head: str, title: str, body: str) -> int:
        """Return PR 1 or 2 according to branch head."""
        return 1 if "t1" in head else 2

    def pr_head(self, number: int) -> str:
        """Return the matching PR head sha based on number."""
        if number == 1:
            return "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2"
        return "b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3"

    def pr_files(self, number: int) -> list[str]:
        """Return safe docs."""
        return ["docs/quality/edge-cases/collections.md"]

    def merge(self, number: int, sha: str) -> str:
        """Assert sha matches pr_head(number) and return distinct digest."""
        expected = self.pr_head(number)
        assert sha == expected, f"sha {sha} != pr_head {expected}"
        if number == 1:
            return "c" * 40
        return "d" * 40

    def merged_commit(self, number: int, branch: str, sha: str) -> None:
        """Return None."""
        return None


def test_watch_main_first_receipt_per_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """First invocation returns zero with only t1 merged; second adds only t2."""
    # Two legal R0 status rows: t1 and t2
    status_file = tmp_path / "status.json"
    status_file.write_text(
        json.dumps(
            [
                {
                    "id": "t1",
                    "title": "First task",
                    "branch": "local/t1",
                    "sha": "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2",
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                {
                    "id": "t2",
                    "title": "Second task",
                    "branch": "local/t2",
                    "sha": "b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3",
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
            ]
        )
    )

    # Initially missing ledger path
    ledger_file = tmp_path / "ledger.json"
    patterns_file = tmp_path / "patterns.txt"
    patterns_file.write_text("config/**\n")

    # Monkeypatch before each call
    fake_gh_t1 = FakeGitHub("local/t1")
    monkeypatch.setattr(ig, "GitHub", lambda *a, **k: fake_gh_t1)
    monkeypatch.setattr(
        sys.modules["github_client"], "token_from_keychain", MagicMock(return_value="tok")
    )
    monkeypatch.setattr(
        sys.modules["github_client"],
        "urllib_transport",
        MagicMock(return_value=(200, {"sha": "x"})),
    )

    # First invocation with --watch-main (not in baseline)
    result1 = ig.main(
        [
            "--watch-main",
            "--repo",
            "owner/repo",
            "--status",
            str(status_file),
            "--ledger",
            str(ledger_file),
            "--patterns",
            str(patterns_file),
        ]
    )

    # Red expected because --watch-main is not in the baseline
    assert result1 == 0
    saved = json.loads(ledger_file.read_text())
    assert [m["item"] for m in saved["merges"]] == ["t1"]

    # Second invocation should add only t2
    fake_gh_t2 = FakeGitHub("local/t2")
    monkeypatch.setattr(ig, "GitHub", lambda *a, **k: fake_gh_t2)

    result2 = ig.main(
        [
            "--watch-main",
            "--repo",
            "owner/repo",
            "--status",
            str(status_file),
            "--ledger",
            str(ledger_file),
            "--patterns",
            str(patterns_file),
        ]
    )

    assert result2 == 0
    saved2 = json.loads(ledger_file.read_text())
    assert [m["item"] for m in saved2["merges"]] == ["t1", "t2"]
    assert [m["sha"] for m in saved2["merges"]] == ["c" * 40, "d" * 40]
