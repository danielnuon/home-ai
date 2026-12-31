"""Tests that factory_pass passes --watch-main to the integrator."""

import subprocess
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import ci_report  # noqa: E402
import factory_pass  # noqa: E402
import github_client  # noqa: E402
import integrator  # noqa: E402
import main_heal  # noqa: E402
import validator  # noqa: E402

HEAD = "a" * 40
MARKER = "made-up-marker"


class FakeGitHub:
    """A main whose newest commit has the state in ``state``."""

    state = "green"
    made = 0

    def __init__(self, _repo: str, _token: str, _transport: object) -> None:
        """Count the clients."""
        FakeGitHub.made += 1

    def main_sha(self) -> str:
        """Main's newest commit."""
        return HEAD

    def check_state(self, _sha: str) -> str:
        """The same state in GitHub's words."""
        return {"red": "failure", "green": "success"}[self.state]

    def _main_history(self) -> list[tuple[str, str, str]]:
        """One green commit."""
        return [(HEAD, "b" * 40, "success")]

    def failed_jobs(self, sha: str) -> list[str]:
        """No failed jobs."""
        return []

    def rerun_failed(self, sha: str) -> None:
        """No-op."""


@pytest.fixture
def queue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A switched-on queue, a made-up GitHub and nothing to merge or to check."""
    root = tmp_path / "queue"
    root.mkdir()
    (root / factory_pass.SWITCH).touch()
    (root / "status.json").write_text('{"tasks": []}')
    monkeypatch.setattr(sys, "argv", ["factory_pass", str(root), str(tmp_path)])
    for name, value in (("state", "green"), ("made", 0)):
        monkeypatch.setattr(FakeGitHub, name, value)
    monkeypatch.setattr(github_client, "GitHub", FakeGitHub)
    monkeypatch.setattr(github_client, "token_from_keychain", lambda: MARKER)
    monkeypatch.setattr(validator, "COMMIT_FILE", str(tmp_path / "none"))
    return root


def test_integrator_receives_watch_main(queue: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The integrator call includes --watch-main once and never --allow-r1."""
    captured: list[list[str]] = []

    def record(arguments: list[str]) -> int:
        """Record the arguments and return 0."""
        captured.append(arguments)
        return 0

    monkeypatch.setattr(integrator, "main", record)
    monkeypatch.setattr(ci_report, "report", lambda *_a: [])
    monkeypatch.setattr(main_heal, "watch", lambda *_a: [])
    monkeypatch.setattr(github_client, "urllib_transport", lambda *_a: (_a,))
    monkeypatch.setattr(
        subprocess, "run", lambda *_a, **_k: (_ for _ in ()).throw(OSError("no subprocess"))
    )

    assert factory_pass._main() == 0
    assert len(captured) == 1
    args = captured[0]
    assert args.count("--watch-main") == 1
    assert "--allow-r1" not in args
