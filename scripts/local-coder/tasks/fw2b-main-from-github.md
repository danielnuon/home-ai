---
id: fw2b-main-from-github
kind: fix
risk: R2
priority: 4
steps: 20
minutes: 20
data_class: public
depends_on: [fw2-run]
allowed_paths:
  - scripts/local-coder/factory_pass.py
  - tests/aiplatform/test_fw2_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_fw2_run.py tests/aiplatform/test_fw1_due_validation.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/factory_pass.py tests/aiplatform/test_fw2_run.py
  - ruff format --check scripts/local-coder/factory_pass.py tests/aiplatform/test_fw2_run.py
  - mypy --follow-imports=silent scripts/local-coder/factory_pass.py
  - pydoclint scripts/local-coder/factory_pass.py
---
# Factory pass: ask GitHub which commit is main

## Goal
The review of fw2 found that the pass looks at the commit of the queue's checkout, which can be behind, so it could merge while main's newest commit is red. It also says nothing when git fails before the check of an install. Both are repaired, and the tests are written again. The work below is finished and tested: apply it exactly and change nothing else. Never write a file named in the script as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "scripts/local-coder/factory_pass.py",
        r'''origin/main"])
    try:
        git(["merge-base"''',
        r'''origin/main"])

    try:
        git(["merge-base"''',
    ),
    (
        "scripts/local-coder/factory_pass.py",
        r"""    # Step 3: validate if due
    try:
        sha = due_validation(queue, installed, git)
    except Exception:  # noqa: BLE001
        sha = None

    if sha is not None:
        try:
            code = validate(["--queue", str(queue), "--main-sha", sha])
            if code == 0:
                lines.append("validate: ok")
            else:
                lines.append("validate: failed")
        except Exception:  # noqa: BLE001
            lines.append("validate: failed")

""",
        r"""    # Step 3: validate if due
    try:
        sha = due_validation(queue, installed, git)
        if sha is not None:
            code = validate(["--queue", str(queue), "--main-sha", sha])
            lines.append("validate: ok" if code == 0 else "validate: failed")
    except Exception:  # noqa: BLE001
        lines.append("validate: failed")

""",
    ),
    (
        "scripts/local-coder/factory_pass.py",
        r'''def _main() -> int:
    """Entry point: read installed commit, check CI, integrate, validate."""
    import sys

    import integrator
    import validator
    from github_client import GitHub, token_from_keychain, urllib_transport

    queue = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    checkout = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(".")

    # Read installed commit from validator.COMMIT_FILE
    try:
        with Path(validator.COMMIT_FILE).open("rb") as fh:
            data = fh.read(43)
        installed = data.strip().decode("ascii") if data else ""
    except OSError:
        installed = ""

    def main_sha() -> str:
        try:
            result = subprocess.run(
                ["git", "-C", checkout, "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode != 0:
                raise OSError("git rev-parse failed")
            return result.stdout.strip()
        except OSError:
            return ""

    def main_green() -> bool:
        gh = GitHub(REPO, token_from_keychain(), urllib_transport)
        sha = main_sha()
        if not sha:
            return False
        return gh.check_state(sha) == "success"

    def git(args: Sequence[str]) -> str:
        result = subprocess.run(
            ["git", "-C", checkout, *args],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.returncode != 0:
            raise OSError("git failed")
        return result.stdout.strip()

''',
        r'''def _main() -> int:
    """One pass on the queue folder and the checkout given as the two arguments."""
    import github_client
    import integrator
    import validator

    queue, checkout = (Path(argument) for argument in sys.argv[1:3])

    def main_green() -> bool:
        """Ask GitHub, because the checkout may be behind ``main``."""
        token = github_client.token_from_keychain()
        github = github_client.GitHub(REPO, token, github_client.urllib_transport)
        return github.check_state(github.main_sha()) == "success"

    def git(args: Sequence[str]) -> str:
        """Run git in the checkout; an error never holds what git said."""
        command = ["git", "-C", str(checkout), *args]
        # A git that hangs raises TimeoutExpired: then the check failed, not the install.
        done = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
        if done.returncode != 0:
            raise OSError("git failed")
        return done.stdout.strip()

''',
    ),
    (
        "scripts/local-coder/factory_pass.py",
        r"""        installed=installed,
        git=git,
""",
        r"""        installed=validator._commit(),
        git=git,
""",
    ),
    (
        "scripts/local-coder/factory_pass.py",
        r"""import subprocess
from coll""",
        r"""import subprocess
import sys
from coll""",
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Write tests/aiplatform/test_fw2_run.py with this text.
```python
"""One factory pass: merge what is approved, then check the install (fw2)."""

import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import factory_pass  # noqa: E402
import github_client  # noqa: E402
import integrator  # noqa: E402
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
    assert (done.stdout, done.stderr) == ("factory: off\n", "")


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
    monkeypatch.setattr(sys, "argv", ["factory_pass", str(bench.queue), str(bench.checkout)])
    monkeypatch.setattr(validator, "COMMIT_FILE", str(tmp_path / "commit"))
    monkeypatch.setattr(github_client, "GitHub", FakeGitHub)
    monkeypatch.setattr(github_client, "token_from_keychain", lambda: MARKER)
    monkeypatch.setattr(integrator, "main", bench.fake("integrate"))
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
    assert capsys.readouterr().out.splitlines() == [line, "validate: ok"]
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
    assert (shown.out, shown.err) == ("integrate: ok\nvalidate: failed\n", "")


@pytest.mark.parametrize("content", [None, b"\xff" * 40, b"abc\n"])
def test_an_unknown_install_is_not_checked(
    program: Bench, tmp_path: Path, capsys: pytest.CaptureFixture[str], content: bytes | None
) -> None:
    """A missing or broken commit file stops nothing."""
    (tmp_path / "commit").unlink()
    if content is not None:
        (tmp_path / "commit").write_bytes(content)
    assert factory_pass._main() == 0
    assert capsys.readouterr().out == "integrate: ok\n"
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
