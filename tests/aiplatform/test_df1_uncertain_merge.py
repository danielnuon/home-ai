"""Test that integrator.main stops when a merge reply is lost."""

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


class FakeGitHub:
    """Minimal fake GitHub for testing."""

    def __init__(self) -> None:
        """Initialize the fake GitHub client."""
        self.ci_state = "success"
        self._main_sha = "main_sha"
        self._pr_number = 100
        self._pr_head = "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2"
        self._pr_files = ["docs/quality/edge-cases/collections.md"]
        self._merged = False
        self._merge_sha = "f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1"
        self._open_pr_raises: Exception | None = None
        self.calls: list[str] = []

    def check_state(self, sha: str, name: str = "ci") -> str:
        """Return the configured CI state."""
        self.calls.append("check_state")
        return self.ci_state

    def main_sha(self) -> str:
        """Return the configured main sha."""
        self.calls.append("main_sha")
        return self._main_sha

    def open_pr(self, head: str, title: str, body: str) -> int:
        """Return the next PR number or raise if configured."""
        self.calls.append("open_pr")
        if self._open_pr_raises:
            exc = self._open_pr_raises
            self._open_pr_raises = None
            raise exc
        n = self._pr_number
        self._pr_number += 1
        return n

    def pr_head(self, number: int) -> str:
        """Return the PR head sha."""
        self.calls.append("pr_head")
        return self._pr_head

    def pr_files(self, number: int) -> list[str]:
        """Return the PR files."""
        self.calls.append("pr_files")
        return self._pr_files

    def merge(self, number: int, sha: str) -> str:
        """Raise OSError to simulate lost reply."""
        self.calls.append("merge")
        raise OSError("lost reply")

    def merged_commit(self, number: int, branch: str, sha: str) -> str | None:
        """Return None for unmerged PR."""
        self.calls.append("merged_commit")
        return None


@pytest.mark.usefixtures("tmp_path")
def test_lost_merge_reply_stops_processing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulate first merge() raising OSError and verify second task is skipped."""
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

    # Create fake GitHub
    fake_gh = FakeGitHub()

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
                "--watch-main",
            ]
        )

    f.getvalue()

    # Verify exit code is 1 due to OSError
    assert result == 1
    # Verify first PR number is durable in ledger
    saved_ledger = json.loads(ledger_file.read_text())
    assert saved_ledger["prs"]["t1"] == 100
    # Verify second task was NOT opened (no PR recorded for t2)
    assert "t2" not in saved_ledger["prs"]
    # Verify merge was called for t1 and raised OSError
    assert "merge" in fake_gh.calls
    # Verify open_pr was called for t1 but NOT for t2
    open_pr_calls = [c for c in fake_gh.calls if c == "open_pr"]
    assert len(open_pr_calls) == 1
