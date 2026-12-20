"""Tests for integrator.red_main and integrator.main (ig6-main)."""

import json
import sys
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

from github_client import GitHubError  # noqa: E402


class FakeGitHub:
    """Minimal fake GitHub for testing."""

    def __init__(
        self,
        ci_state: str = "success",
        main_sha: str = "main_sha",
        pr_head: str = "sha1",
        pr_files: list[str] | None = None,
    ) -> None:
        """Initialize the fake GitHub client.

        Args:
            ci_state: The CI state to return from check_state.
            main_sha: The main branch sha to return from main_sha.
            pr_head: The PR head sha to return from pr_head.
            pr_files: The PR files to return from pr_files.
        """
        self.ci_state = ci_state
        self._main_sha = main_sha
        self._pr_number = 1
        self._pr_head = pr_head
        self._pr_files = pr_files or []
        self._merged = False
        self._merge_sha = "merged_sha"
        self._open_pr_raises: Exception | None = None

    def check_state(self, sha: str, name: str = "ci") -> str:
        """Return the configured CI state."""
        return self.ci_state

    def main_sha(self) -> str:
        """Return the configured main sha."""
        return self._main_sha

    def open_pr(self, head: str, title: str, body: str) -> int:
        """Return the next PR number or raise if configured."""
        if self._open_pr_raises:
            exc = self._open_pr_raises
            self._open_pr_raises = None
            raise exc
        self._pr_number += 1
        return self._pr_number

    def pr_head(self, number: int) -> str:
        """Return the configured PR head sha."""
        return self._pr_head

    def pr_files(self, number: int) -> list[str]:
        """Return the configured PR files."""
        return self._pr_files

    def merge(self, number: int, sha: str) -> str:
        """Return the configured merge sha."""
        self._merged = True
        return self._merge_sha


class TestRedMain:
    """Tests for red_main."""

    def test_red_main_ci_failure_all_in_ledger(self) -> None:
        """When ci is failure and all since_green shas are in ledger, return reversed."""
        gh = FakeGitHub(ci_state="failure")
        ledger = {
            "version": 1,
            "merges": [
                {
                    "sha": "m1",
                    "item": "a",
                    "risk": "R0",
                    "owner_tapped": False,
                    "reverted": False,
                    "escape": False,
                    "date": "2025-01-01",
                },
                {
                    "sha": "m2",
                    "item": "b",
                    "risk": "R0",
                    "owner_tapped": False,
                    "reverted": False,
                    "escape": False,
                    "date": "2025-01-01",
                },
            ],
            "seeded": [],
            "prs": {},
        }
        result = ig.red_main(gh, ledger, ["m1", "m2"])
        assert result == (["m2", "m1"], False)

    def test_red_main_ci_failure_one_not_in_ledger(self) -> None:
        """When ci is failure and one sha is not in ledger, return ([], True)."""
        gh = FakeGitHub(ci_state="failure")
        ledger = {
            "version": 1,
            "merges": [
                {
                    "sha": "m1",
                    "item": "a",
                    "risk": "R0",
                    "owner_tapped": False,
                    "reverted": False,
                    "escape": False,
                    "date": "2025-01-01",
                },
            ],
            "seeded": [],
            "prs": {},
        }
        result = ig.red_main(gh, ledger, ["m1", "m2"])
        assert result == ([], True)


class TestMain:
    """Tests for main."""

    def test_main_one_task_merge(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """One ready task with a fake GitHub that merges: exit 0, ledger saved, stdout line."""
        # Create status file
        status_file = tmp_path / "status.json"
        status_file.write_text(
            json.dumps(
                [
                    {
                        "id": "t1",
                        "title": "Test task",
                        "branch": "local/t1",
                        "sha": "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2",
                        "risk": "R0",
                        "state": "review",
                        "review": "approve",
                    }
                ]
            )
        )

        # Create ledger file
        ledger_file = tmp_path / "ledger.json"
        ledger_file.write_text(json.dumps({"version": 1, "merges": [], "seeded": [], "prs": {}}))

        # Create patterns file protecting config/**
        patterns_file = tmp_path / "patterns.txt"
        patterns_file.write_text("config/**\n")

        # Create fake GitHub with realistic values
        fake_gh = FakeGitHub(
            ci_state="success",
            pr_head="a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2",
            pr_files=["docs/quality/edge-cases/collections.md"],
        )
        fake_gh._merge_sha = "c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4"

        # Create fake token_from_keychain
        fake_token = MagicMock(return_value="fake_token")

        # Create fake urllib_transport
        fake_transport = MagicMock(return_value=(200, {"sha": "merged_sha", "merged": True}))

        # Patch the module
        monkeypatch.setattr(ig, "GitHub", lambda *a, **k: fake_gh)
        monkeypatch.setattr(sys.modules["github_client"], "token_from_keychain", fake_token)
        monkeypatch.setattr(sys.modules["github_client"], "urllib_transport", fake_transport)

        # Capture stdout
        import io
        from contextlib import redirect_stdout

        f = io.StringIO()
        with redirect_stdout(f):
            result = ig.main(
                [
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

        output = f.getvalue()

        assert result == 0
        assert "t1: merge (all checks passed)" in output

        # Check ledger was saved with one merge
        saved_ledger = json.loads(ledger_file.read_text())
        assert len(saved_ledger["merges"]) == 1
        assert saved_ledger["merges"][0]["item"] == "t1"

    def test_main_github_error(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """A fake open_pr raises GitHubError(500, "x"): prints error, next task runs, exit 1."""
        # Create status file with two tasks
        status_file = tmp_path / "status.json"
        status_file.write_text(
            json.dumps(
                [
                    {
                        "id": "t1",
                        "title": "Task one",
                        "branch": "local/t1",
                        "sha": "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2",
                        "risk": "R0",
                        "state": "review",
                        "review": "approve",
                    },
                    {
                        "id": "t2",
                        "title": "Task two",
                        "branch": "local/t2",
                        "sha": "d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5",
                        "risk": "R0",
                        "state": "review",
                        "review": "approve",
                    },
                ]
            )
        )

        # Create ledger file
        ledger_file = tmp_path / "ledger.json"
        ledger_file.write_text(json.dumps({"version": 1, "merges": [], "seeded": [], "prs": {}}))

        # Create patterns file protecting config/**
        patterns_file = tmp_path / "patterns.txt"
        patterns_file.write_text("config/**\n")

        # Create fake GitHub that raises on first open_pr
        fake_gh = FakeGitHub(
            ci_state="success",
            pr_head="d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5",
            pr_files=["docs/quality/edge-cases/collections.md"],
        )
        fake_gh._merge_sha = "f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1"
        fake_gh._open_pr_raises = GitHubError(500, "x")

        # Create fake token_from_keychain
        fake_token = MagicMock(return_value="fake_token")

        # Create fake urllib_transport
        fake_transport = MagicMock(return_value=(200, {"sha": "merged_sha", "merged": True}))

        # Patch the module
        monkeypatch.setattr(ig, "GitHub", lambda *a, **k: fake_gh)
        monkeypatch.setattr(sys.modules["github_client"], "token_from_keychain", fake_token)
        monkeypatch.setattr(sys.modules["github_client"], "urllib_transport", fake_transport)

        # Capture stdout
        import io
        from contextlib import redirect_stdout

        f = io.StringIO()
        with redirect_stdout(f):
            result = ig.main(
                [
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

        output = f.getvalue()

        assert result == 1
        assert "t1: x" in output
        # t2 should still run (it will succeed since _open_pr_raises is only set once)
        assert "t2:" in output

        # Verify t2 actually succeeded in the saved ledger
        saved_ledger = json.loads(ledger_file.read_text())
        assert len(saved_ledger["merges"]) == 1
        assert saved_ledger["merges"][0]["item"] == "t2"
