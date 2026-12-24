"""One factory pass: merge what is approved, then check the install (fw2)."""

import subprocess
import sys
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import factory_pass  # noqa: E402
import github_client  # noqa: E402
import integrator  # noqa: E402
import main_heal  # noqa: E402
import validator  # noqa: E402

INSTALLED, MAIN = "a" * 40, "c" * 40
MARKER = "made-up-marker"
SKIPPED = "integrate: skipped, main is not green"


class Bench:
    """A queue folder with the pass switched on, and fakes that remember their calls."""

    def __init__(self, root: Path) -> None:
        """Green, nothing wrong, and an install that main holds and nobody checked yet."""
        self.queue = root / "queue"
        self.checkout = root / "checkout"
        self.queue.mkdir()
        self.checkout.mkdir()
        (self.queue / factory_pass.SWITCH).touch()
        self.calls: list[tuple[str, Any]] = []
        self.answers: dict[str, Any] = {"git": "", "green": True, "integrate": 0, "validate": 0}

    def fake(self, name: str) -> Callable[..., Any]:
        """Remember the call, then give the answer or raise it."""

        def call(*args: Any, **_options: Any) -> Any:
            """One call."""
            self.calls.append((name, *args))
            answer = self.answers[name]
            if isinstance(answer, Exception):
                raise answer
            return answer

        return call

    def run(self, installed: str = INSTALLED) -> list[str]:
        """One pass."""
        fakes = [self.fake(name) for name in ("git", "green", "integrate", "validate")]
        return factory_pass.run(self.queue, self.checkout, installed, *fakes)

    def made(self, name: str) -> list[Sequence[str]]:
        """The arguments of every call of one fake."""
        return [call[1] for call in self.calls if call[0] == name]


def said(out: str) -> list[str]:
    """The printed lines without the UTC time that each must start with."""
    rows = [line.split(" ", 1) for line in out.splitlines()]
    assert all(datetime.fromisoformat(row[0]).utcoffset() == timedelta(0) for row in rows)
    return [row[1] for row in rows]


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    """Everything in order."""
    return Bench(tmp_path)


@pytest.mark.parametrize("kind", ["missing", "link", "folder"])
def test_switched_off_calls_nothing(bench: Bench, kind: str) -> None:
    """Only a real file turns it on."""
    switch = bench.queue / factory_pass.SWITCH
    switch.rename(bench.queue / "other")
    if kind == "link":
        switch.symlink_to(bench.queue / "other")
    if kind == "folder":
        switch.mkdir()
    assert bench.run() == ["factory: off"]
    assert bench.calls == []


def test_a_good_pass(bench: Bench) -> None:
    """Exactly the documented arguments, and never --allow-r1."""
    assert bench.run() == ["integrate: ok", "validate: ok"]
    assert bench.made("integrate") == [
        [
            "--repo",
            "danielnuon/home-ai",
            "--status",
            str(bench.queue / "status.json"),
            "--ledger",
            str(bench.queue / "ledger.json"),
            "--patterns",
            str(bench.checkout / "config/factory/protected_paths.txt"),
        ]
    ]
    assert bench.made("validate") == [["--queue", str(bench.queue), "--main-sha", INSTALLED]]


@pytest.mark.parametrize("green", [False, RuntimeError(MARKER)])
def test_nothing_merges_unless_main_is_green(bench: Bench, green: object) -> None:
    """The install is checked all the same."""
    bench.answers["green"] = green
    assert bench.run() == [SKIPPED, "validate: ok"]
    assert bench.made("integrate") == []


@pytest.mark.parametrize("answer", [1, RuntimeError(MARKER)])
def test_a_step_that_failed(bench: Bench, answer: object) -> None:
    """Each step says so without the error's text, and the other still runs."""
    bench.answers["integrate"] = answer
    assert bench.run() == ["integrate: failed", "validate: ok"]
    bench.answers |= {"integrate": 0, "validate": answer}
    assert bench.run() == ["integrate: ok", "validate: failed"]


def test_git_that_fails_is_a_failed_check(bench: Bench) -> None:
    """The commit to compare with is not known, so nothing is validated."""
    bench.answers["git"] = OSError(MARKER)
    assert bench.run() == ["integrate: ok", "validate: failed"]
    assert bench.made("validate") == []


def test_not_due_says_nothing(bench: Bench) -> None:
    """Without an installed commit there is nothing to check."""
    assert bench.run("") == ["integrate: ok"]


def test_as_a_program(bench: Bench) -> None:
    """Switched off, it needs neither the keychain nor git."""
    (bench.queue / factory_pass.SWITCH).unlink()
    command = [sys.executable, str(LOCAL_CODER / "factory_pass.py")]
    done = subprocess.run(
        [*command, str(bench.queue), str(bench.checkout)],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    assert (said(done.stdout), done.stderr) == (["factory: off"], "")


class FakeGitHub:
    """A GitHub whose main is at MAIN; only that commit passed."""

    state = "success"

    def __init__(self, repo: str, token: str, transport: object) -> None:
        """Check what the pass hands over."""
        assert (repo, token) == (factory_pass.REPO, MARKER)
        assert transport is github_client.urllib_transport

    def main_sha(self) -> str:
        """Main's newest commit."""
        return MAIN

    def check_state(self, sha: str) -> str:
        """The state of main's newest commit; any other commit is unknown."""
        return self.state if sha == MAIN else "missing"


@pytest.fixture
def program(bench: Bench, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Bench:
    """The program with made-up GitHub, git, integrator, validator and installed commit."""
    (tmp_path / "commit").write_text(INSTALLED + "\n")
    (bench.queue / "status.json").write_text('{"tasks": []}')
    monkeypatch.setattr(sys, "argv", ["factory_pass", str(bench.queue), str(bench.checkout)])
    monkeypatch.setattr(validator, "COMMIT_FILE", str(tmp_path / "commit"))
    monkeypatch.setattr(github_client, "GitHub", FakeGitHub)
    monkeypatch.setattr(github_client, "token_from_keychain", lambda: MARKER)
    monkeypatch.setattr(integrator, "main", bench.fake("integrate"))
    monkeypatch.setattr(main_heal, "watch", lambda *_arguments: [])
    monkeypatch.setattr(validator, "main", bench.fake("validate"))
    monkeypatch.setattr(factory_pass.subprocess, "run", bench.fake("git"))
    bench.answers["git"] = subprocess.CompletedProcess([], 0, "", "")
    return bench


@pytest.mark.parametrize(
    ("state", "line"), [("success", "integrate: ok"), ("failure", SKIPPED), ("pending", SKIPPED)]
)
def test_the_program_asks_github_about_main(
    program: Bench,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    state: str,
    line: str,
) -> None:
    """The newest commit on GitHub counts, not the one the checkout is at."""
    monkeypatch.setattr(FakeGitHub, "state", state)
    assert factory_pass._main() == 0
    assert said(capsys.readouterr().out) == [line, "validate: ok"]
    git = ["git", "-C", str(program.checkout)]
    assert [command[:3] for command in program.made("git")] == [git, git]
    assert program.made("validate")[0][-1] == INSTALLED


@pytest.mark.parametrize(
    "answer",
    [subprocess.TimeoutExpired("git", 60, MARKER), subprocess.CompletedProcess([], 1, "", MARKER)],
)
def test_git_faults_hold_no_output(
    program: Bench, capsys: pytest.CaptureFixture[str], answer: object
) -> None:
    """A git that hangs or fails is a failed check."""
    program.answers["git"] = answer
    assert factory_pass._main() == 0
    shown = capsys.readouterr()
    assert (said(shown.out), shown.err) == (["integrate: ok", "validate: failed"], "")


@pytest.mark.parametrize("content", [None, b"\xff" * 40, b"abc\n"])
def test_an_unknown_install_is_not_checked(
    program: Bench, tmp_path: Path, capsys: pytest.CaptureFixture[str], content: bytes | None
) -> None:
    """A missing or broken commit file stops nothing."""
    (tmp_path / "commit").unlink()
    if content is not None:
        (tmp_path / "commit").write_bytes(content)
    assert factory_pass._main() == 0
    assert said(capsys.readouterr().out) == ["integrate: ok"]
