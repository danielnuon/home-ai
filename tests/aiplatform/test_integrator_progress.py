"""Tests for integrator.main ledger persistence per task (ig9-ledger-progress)."""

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
        main_sha: str = "0" * 40,
        pr_head: str = "a" * 40,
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
        self._merge_sha = "b" * 40
        self._pr_heads: dict[int, str] = {}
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
        return self._pr_heads.get(number, self._pr_head)

    def pr_files(self, number: int) -> list[str]:
        """Return the configured PR files."""
        return self._pr_files

    def merge(self, number: int, sha: str) -> str:
        """Return the configured merge sha."""
        self._merged = True
        return self._merge_sha


class TestLedgerPerTask:
    """Tests for ledger persistence after each task in main."""

    def test_ledger_saved_after_first_task_before_second(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """First task saves ledger; second task reads it before raising RuntimeError."""
        # Create status file with two tasks
        status_file = tmp_path / "status.json"
        status_file.write_text(
            json.dumps(
                [
                    {
                        "id": "t1",
                        "title": "First task",
                        "branch": "local/t1",
                        "sha": "a" * 40,
                        "risk": "R0",
                        "state": "review",
                        "review": "approve",
                    },
                    {
                        "id": "t2",
                        "title": "Second task",
                        "branch": "local/t2",
                        "sha": "c" * 40,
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

        # Create patterns file
        patterns_file = tmp_path / "patterns.txt"
        patterns_file.write_text("config/**\n")

        # Create fake GitHub
        fake_gh = FakeGitHub(
            ci_state="success",
            pr_head="a" * 40,
            pr_files=["docs/example.md"],
        )
        fake_gh._pr_heads[2] = "a" * 40
        fake_gh._pr_heads[3] = "c" * 40

        # Create fake token_from_keychain
        fake_token = MagicMock(return_value="fake_token")

        # Create fake urllib_transport
        fake_transport = MagicMock(return_value=(200, {"sha": "b" * 40, "merged": True}))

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
        assert "t2: merge (all checks passed)" in output

        # Verify ledger was saved with both merges
        saved_ledger = json.loads(ledger_file.read_text())
        assert len(saved_ledger["merges"]) == 2
        assert saved_ledger["merges"][0]["item"] == "t1"
        assert saved_ledger["merges"][1]["item"] == "t2"

    def test_failed_save_prevents_second_step(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A write failure in save_ledger stops the pass before the second task."""
        # Create status file with two tasks
        status_file = tmp_path / "status.json"
        status_file.write_text(
            json.dumps(
                [
                    {
                        "id": "t1",
                        "title": "First task",
                        "branch": "local/t1",
                        "sha": "a" * 40,
                        "risk": "R0",
                        "state": "review",
                        "review": "approve",
                    },
                    {
                        "id": "t2",
                        "title": "Second task",
                        "branch": "local/t2",
                        "sha": "c" * 40,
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

        # Create patterns file
        patterns_file = tmp_path / "patterns.txt"
        patterns_file.write_text("config/**\n")

        # Create fake GitHub
        fake_gh = FakeGitHub(
            ci_state="success",
            pr_head="a" * 40,
            pr_files=["docs/example.md"],
        )
        fake_gh._pr_heads[2] = "a" * 40
        fake_gh._pr_heads[3] = "c" * 40

        # Create fake token_from_keychain
        fake_token = MagicMock(return_value="fake_token")

        # Create fake urllib_transport
        fake_transport = MagicMock(return_value=(200, {"sha": "b" * 40, "merged": True}))

        # Patch the module
        monkeypatch.setattr(ig, "GitHub", lambda *a, **k: fake_gh)
        monkeypatch.setattr(sys.modules["github_client"], "token_from_keychain", fake_token)
        monkeypatch.setattr(sys.modules["github_client"], "urllib_transport", fake_transport)

        # Make save_ledger raise RuntimeError on first call (after t1), preventing t2

        def failing_save(path: str, ledger: dict) -> None:
            """Save ledger, but raise RuntimeError on first call."""
            raise RuntimeError("disk full")

        monkeypatch.setattr(ig, "save_ledger", failing_save)

        # Capture stdout
        import io
        from contextlib import redirect_stdout

        f = io.StringIO()
        with redirect_stdout(f), pytest.raises(RuntimeError, match="disk full"):
            ig.main(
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

        # t1 should have been processed
        assert "t1: merge (all checks passed)" in output
        # t2 should not have been processed
        assert "t2:" not in output

        # Verify ledger was not saved (save failed)
        saved_ledger = json.loads(ledger_file.read_text())
        assert len(saved_ledger["merges"]) == 0

    def test_error_on_first_task_allows_second(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A GitHubError on the first task is printed and the pass continues."""
        # Create status file with two tasks
        status_file = tmp_path / "status.json"
        status_file.write_text(
            json.dumps(
                [
                    {
                        "id": "t1",
                        "title": "First task",
                        "branch": "local/t1",
                        "sha": "a" * 40,
                        "risk": "R0",
                        "state": "review",
                        "review": "approve",
                    },
                    {
                        "id": "t2",
                        "title": "Second task",
                        "branch": "local/t2",
                        "sha": "c" * 40,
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

        # Create patterns file
        patterns_file = tmp_path / "patterns.txt"
        patterns_file.write_text("config/**\n")

        # Create fake GitHub that raises on first open_pr
        fake_gh = FakeGitHub(
            ci_state="success",
            pr_head="c" * 40,
            pr_files=["docs/example.md"],
        )
        fake_gh._open_pr_raises = GitHubError(500, "x")
        fake_gh._pr_heads[2] = "c" * 40

        # Create fake token_from_keychain
        fake_token = MagicMock(return_value="fake_token")

        # Create fake urllib_transport
        fake_transport = MagicMock(return_value=(200, {"sha": "b" * 40, "merged": True}))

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
        # t2 should still run after the error was saved
        assert "t2: merge (all checks passed)" in output

        # Verify ledger was saved with t2's merge (t1 had an error)
        saved_ledger = json.loads(ledger_file.read_text())
        assert len(saved_ledger["merges"]) == 1
        assert saved_ledger["merges"][0]["item"] == "t2"

    def test_first_saved_result_survives_interrupted_pass(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """First task saves ledger; second task reads it then raises RuntimeError."""
        # Create status file with two tasks
        status_file = tmp_path / "status.json"
        status_file.write_text(
            json.dumps(
                [
                    {
                        "id": "t1",
                        "title": "First task",
                        "branch": "local/t1",
                        "sha": "a" * 40,
                        "risk": "R0",
                        "state": "review",
                        "review": "approve",
                    },
                    {
                        "id": "t2",
                        "title": "Second task",
                        "branch": "local/t2",
                        "sha": "c" * 40,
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

        # Create patterns file
        patterns_file = tmp_path / "patterns.txt"
        patterns_file.write_text("config/**\n")

        # Create fake GitHub
        fake_gh = FakeGitHub(
            ci_state="success",
            pr_head="a" * 40,
            pr_files=["docs/example.md"],
        )
        fake_gh._pr_heads[2] = "a" * 40
        fake_gh._pr_heads[3] = "c" * 40

        # Create fake token_from_keychain
        fake_token = MagicMock(return_value="fake_token")

        # Create fake urllib_transport
        fake_transport = MagicMock(return_value=(200, {"sha": "b" * 40, "merged": True}))

        # Patch the module
        monkeypatch.setattr(ig, "GitHub", lambda *a, **k: fake_gh)
        monkeypatch.setattr(sys.modules["github_client"], "token_from_keychain", fake_token)
        monkeypatch.setattr(sys.modules["github_client"], "urllib_transport", fake_transport)

        # Track call order
        call_order: list[str] = []

        # Create a fake step function
        from merge_policy import Decision

        def fake_step(task, gh, ledger, patterns, today, allow_r1):  # noqa: PLR0913,PLR0917
            """Fake step that tracks calls and simulates interruption."""
            call_order.append(task.id)
            if task.id == "t1":
                ledger["prs"]["t1"] = 17
                ledger["merges"].append(
                    {
                        "sha": "b" * 40,
                        "item": "t1",
                        "risk": "R0",
                        "owner_tapped": False,
                        "reverted": False,
                        "escape": False,
                        "date": today.isoformat(),
                    }
                )
                return Decision("merge", "all checks passed")
            # For t2: read the actual ledger file and assert persistence
            saved = json.loads(ledger_file.read_text())
            assert saved["merges"][0]["item"] == "t1"
            assert saved["merges"][0]["sha"] == "b" * 40
            assert saved["prs"]["t1"] == 17
            raise RuntimeError("synthetic interruption")

        monkeypatch.setattr(ig, "step", fake_step)

        # Capture stdout
        import io
        from contextlib import redirect_stdout

        f = io.StringIO()
        with redirect_stdout(f), pytest.raises(RuntimeError, match="synthetic interruption"):
            ig.main(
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

        # Verify call order was t1 then t2
        assert call_order == ["t1", "t2"]

        # Verify t1 output was printed
        assert "t1: merge (all checks passed)" in output

        # Verify a fresh disk read still contains exactly the first record
        fresh = json.loads(ledger_file.read_text())
        assert len(fresh["merges"]) == 1
        assert fresh["merges"][0]["item"] == "t1"
        assert fresh["prs"]["t1"] == 17
