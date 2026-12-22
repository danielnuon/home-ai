"""Tests for integrator.ready envelope handling and main edge cases (ig8-status-envelope)."""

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

# Canonical synthetic values matching the branch under review.
MAIN_SHA = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
PR_HEAD = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
MERGE_SHA = "cccccccccccccccccccccccccccccccccccccccc"


class FakeGitHub:
    """Minimal fake GitHub for testing."""

    def __init__(
        self,
        ci_state: str = "success",
        main_sha: str = MAIN_SHA,
        pr_head: str = PR_HEAD,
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
        self._merge_sha = MERGE_SHA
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
            raise self._open_pr_raises
        self._pr_number += 1
        return self._pr_number

    def pr_head(self, n: int) -> str:
        """Return the configured PR head."""
        return self._pr_head

    def pr_files(self, n: int) -> list[str]:
        """Return the configured PR files."""
        return self._pr_files

    def merge(self, n: int, sha: str) -> str:
        """Return the merge sha."""
        self._merged = True
        return self._merge_sha


def _make_status_file(tmp_path: Path, data: list | dict) -> Path:
    """Write *data* as JSON to a status file in *tmp_path*."""
    status_file = tmp_path / "status.json"
    status_file.write_text(json.dumps(data))
    return status_file


def _make_ledger_file(tmp_path: Path) -> Path:
    """Write an empty ledger to *tmp_path*."""
    ledger_file = tmp_path / "ledger.json"
    ledger_file.write_text(json.dumps({"version": 1, "merges": [], "seeded": [], "prs": {}}))
    return ledger_file


def _make_patterns_file(tmp_path: Path) -> Path:
    """Write a patterns file to *tmp_path*."""
    patterns_file = tmp_path / "patterns.txt"
    patterns_file.write_text("config/**\n")
    return patterns_file


class TestReadyEnvelope:
    """Tests for ready() with envelope and list inputs."""

    def test_ready_plain_list(self) -> None:
        """A plain list of task dicts is returned as ready tasks."""
        tasks = [
            {
                "id": "t1",
                "title": "Test task",
                "branch": "local/t1",
                "sha": PR_HEAD,
                "risk": "R0",
                "state": "review",
                "review": "approve",
            }
        ]
        result = ig.ready(tasks)
        assert len(result) == 1
        assert result[0].id == "t1"

    def test_ready_envelope_with_tasks(self) -> None:
        """A dict envelope with a tasks key extracts the list."""
        envelope = {
            "updated": "2026-01-01",
            "counts": {"total": 1, "ready": 1},
            "tasks": [
                {
                    "id": "t1",
                    "title": "Test task",
                    "branch": "local/t1",
                    "sha": PR_HEAD,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                }
            ],
        }
        result = ig.ready(envelope)
        assert len(result) == 1
        assert result[0].id == "t1"

    def test_ready_envelope_no_tasks_key(self) -> None:
        """A dict without a tasks key raises ValueError."""
        envelope = {"updated": "2026-01-01", "counts": {"total": 0}}
        with pytest.raises(ValueError, match="missing 'tasks' key"):
            ig.ready(envelope)

    def test_ready_envelope_non_list_tasks(self) -> None:
        """A dict with a non-list tasks value raises ValueError."""
        envelope = {"tasks": "not a list"}
        with pytest.raises(ValueError, match="must be a list"):
            ig.ready(envelope)

    def test_ready_non_dict_row(self) -> None:
        """A non-dict row in the list raises ValueError."""
        tasks = ["not a dict"]
        with pytest.raises(ValueError, match="must be a dict"):
            ig.ready(tasks)


class TestMainEnvelope:
    """Tests for main() with envelope inputs and edge cases."""

    def test_main_envelope_no_ready_jobs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> int:
        """Envelope with no ready jobs returns 0 without creating a GitHub client."""
        envelope = {
            "updated": "2026-01-01",
            "counts": {"total": 0, "ready": 0},
            "tasks": [],
        }
        status_file = _make_status_file(tmp_path, envelope)
        _make_ledger_file(tmp_path)
        _make_patterns_file(tmp_path)

        # Patch GitHub to raise if it is ever constructed
        sentinel = MagicMock(side_effect=RuntimeError("GitHub should not be created"))
        monkeypatch.setattr(ig, "GitHub", sentinel)

        # Also use a raising sentinel for token_from_keychain to verify zero calls.
        token_sentinel = MagicMock(side_effect=RuntimeError("token should not be looked up"))
        monkeypatch.setattr(sys.modules["github_client"], "token_from_keychain", token_sentinel)
        monkeypatch.setattr(
            sys.modules["github_client"], "urllib_transport", MagicMock(return_value=(200, {}))
        )

        result = ig.main(
            [
                "--repo",
                "owner/repo",
                "--status",
                str(status_file),
                "--ledger",
                str(tmp_path / "ledger.json"),
                "--patterns",
                str(tmp_path / "patterns.txt"),
            ]
        )

        assert result == 0
        sentinel.assert_not_called()
        token_sentinel.assert_not_called()

    def test_main_envelope_with_ready_jobs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> int:
        """Envelope with ready jobs creates a GitHub client and processes tasks."""
        envelope = {
            "updated": "2026-01-01",
            "counts": {"total": 1, "ready": 1},
            "tasks": [
                {
                    "id": "t1",
                    "title": "Test task",
                    "branch": "local/t1",
                    "sha": PR_HEAD,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                }
            ],
        }
        status_file = _make_status_file(tmp_path, envelope)
        _make_ledger_file(tmp_path)
        _make_patterns_file(tmp_path)

        fake_gh = FakeGitHub(ci_state="success", pr_head=PR_HEAD, pr_files=["docs/example.md"])

        fake_token = MagicMock(return_value="fake_token")
        fake_transport = MagicMock(return_value=(200, {"sha": MERGE_SHA, "merged": True}))

        monkeypatch.setattr(ig, "GitHub", lambda *a, **k: fake_gh)
        monkeypatch.setattr(sys.modules["github_client"], "token_from_keychain", fake_token)
        monkeypatch.setattr(sys.modules["github_client"], "urllib_transport", fake_transport)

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
                    str(tmp_path / "ledger.json"),
                    "--patterns",
                    str(tmp_path / "patterns.txt"),
                ]
            )

        output = f.getvalue()

        assert result == 0
        assert "t1: merge (all checks passed)" in output
        fake_token.assert_called_once()

    def test_main_plain_list_still_works(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> int:
        """A plain list status file still works (backwards compatibility)."""
        status_file = _make_status_file(
            tmp_path,
            [
                {
                    "id": "t1",
                    "title": "Test task",
                    "branch": "local/t1",
                    "sha": PR_HEAD,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                }
            ],
        )
        _make_ledger_file(tmp_path)
        _make_patterns_file(tmp_path)

        fake_gh = FakeGitHub(ci_state="success", pr_head=PR_HEAD, pr_files=["docs/example.md"])

        fake_token = MagicMock(return_value="fake_token")
        fake_transport = MagicMock(return_value=(200, {"sha": MERGE_SHA, "merged": True}))

        monkeypatch.setattr(ig, "GitHub", lambda *a, **k: fake_gh)
        monkeypatch.setattr(sys.modules["github_client"], "token_from_keychain", fake_token)
        monkeypatch.setattr(sys.modules["github_client"], "urllib_transport", fake_transport)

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
                    str(tmp_path / "ledger.json"),
                    "--patterns",
                    str(tmp_path / "patterns.txt"),
                ]
            )

        output = f.getvalue()

        assert result == 0
        assert "t1: merge (all checks passed)" in output
