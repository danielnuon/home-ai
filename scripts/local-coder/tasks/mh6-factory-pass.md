---
id: mh6-factory-pass
kind: feature
risk: R2
priority: 3
steps: 30
minutes: 25
data_class: public
depends_on: [fw4-ci-report]
gates: [done:mh4-watch, done:mh5-rerun-failed]
allowed_paths:
  - scripts/local-coder/factory_pass.py
  - tests/aiplatform/test_mh6_factory_pass.py
  - tests/aiplatform/test_fw2_run.py
  - tests/aiplatform/test_fw4_ci_report.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh6_factory_pass.py tests/aiplatform/test_fw2_run.py tests/aiplatform/test_fw4_ci_report.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/factory_pass.py tests/aiplatform/test_mh6_factory_pass.py tests/aiplatform/test_fw2_run.py tests/aiplatform/test_fw4_ci_report.py
  - ruff format --check scripts/local-coder/factory_pass.py tests/aiplatform/test_mh6_factory_pass.py tests/aiplatform/test_fw2_run.py tests/aiplatform/test_fw4_ci_report.py
  - mypy --follow-imports=silent scripts/local-coder/factory_pass.py
  - pydoclint scripts/local-coder/factory_pass.py
---
# Factory pass: watch main

## Goal
In `_main` of scripts/local-coder/factory_pass.py, print the line of `main_heal.watch` after those of `ci_report.report`, with tools that share the pass's one GitHub client. The module docstring says so. The program tests of the two earlier tasks leave this step out, because their made-up GitHub has no history. Run these three scripts:
```python
from pathlib import Path

path = Path("scripts/local-coder/factory_pass.py")
text = path.read_text()
old = """``main_watch.response`` still needs a reader of ``main``'s CI history, so :func:`run` refuses to
merge while ``main``'s newest commit is not green.
"""
new = """While ``main``'s newest commit is not green, :func:`run` merges nothing and ``main_heal`` repairs
it.
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    import integrator
    import validator
"""
new = """    import integrator
    import main_heal
    import validator
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        return github().failed_jobs(sha)
"""
new = """        return github().failed_jobs(sha)

    def history() -> list[tuple[str, str, str]]:
        \"\"\"The newest commits of ``main`` with their CI state.\"\"\"
        return github()._main_history()

    def rerun(sha: str) -> None:
        \"\"\"Run the failed CI jobs of a commit again.\"\"\"
        github().rerun_failed(sha)
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    _say(ci_report.report(queue, main_green, check_state, failed_jobs))
"""
new = """    _say(ci_report.report(queue, main_green, check_state, failed_jobs))
    tools = main_heal.Tools(history=history, failed_jobs=failed_jobs, rerun=rerun)
    _say(main_heal.watch(queue, tools, datetime.datetime.now(datetime.UTC)))
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

```python
from pathlib import Path

path = Path("tests/aiplatform/test_fw2_run.py")
text = path.read_text()
old = """import integrator  # noqa: E402
import validator"""
new = """import integrator  # noqa: E402
import main_heal  # noqa: E402
import validator"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    monkeypatch.setattr(integrator, "main", bench.fake("integrate"))
"""
new = """    monkeypatch.setattr(integrator, "main", bench.fake("integrate"))
    monkeypatch.setattr(main_heal, "watch", lambda *_arguments: [])
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

```python
from pathlib import Path

path = Path("tests/aiplatform/test_fw4_ci_report.py")
text = path.read_text()
old = """import integrator  # noqa: E402
import validator"""
new = """import integrator  # noqa: E402
import main_heal  # noqa: E402
import validator"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    monkeypatch.setattr(integrator, "main", lambda _arguments: 0)
"""
new = """    monkeypatch.setattr(integrator, "main", lambda _arguments: 0)
    monkeypatch.setattr(main_heal, "watch", lambda *_arguments: [])
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_mh6_factory_pass.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_mh6_factory_pass.py
"""Tests that the factory pass looks at main and starts its repair."""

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

HEAD, BEFORE = "a" * 40, "b" * 40
SKIPPED = "integrate: skipped, main is not green"
MARKER = "made-up-marker"


class FakeGitHub:
    """A main whose newest commit has the state in ``state``; it remembers the reruns."""

    state = "red"
    made = 0
    reruns: tuple[str, ...] = ()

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
        """Two commits; the older one passed."""
        return [(HEAD, BEFORE, self.state), (BEFORE, "c" * 40, "green")]

    def failed_jobs(self, sha: str) -> list[str]:
        """One job, on the newest commit only."""
        assert sha == HEAD
        return ["test"]

    def rerun_failed(self, sha: str) -> None:
        """Remember the commit."""
        FakeGitHub.reruns += (sha,)


@pytest.fixture
def queue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A switched-on queue, a made-up GitHub and nothing to merge or to check."""
    root = tmp_path / "queue"
    root.mkdir()
    (root / factory_pass.SWITCH).touch()
    (root / "status.json").write_text('{"tasks": []}')
    monkeypatch.setattr(sys, "argv", ["factory_pass", str(root), str(tmp_path)])
    for name, value in (("state", "red"), ("made", 0), ("reruns", ())):
        monkeypatch.setattr(FakeGitHub, name, value)
    monkeypatch.setattr(github_client, "GitHub", FakeGitHub)
    monkeypatch.setattr(github_client, "token_from_keychain", lambda: MARKER)
    monkeypatch.setattr(integrator, "main", lambda _arguments: 0)
    monkeypatch.setattr(validator, "COMMIT_FILE", str(tmp_path / "none"))
    return root


def said(capsys: pytest.CaptureFixture[str]) -> list[str]:
    """What one pass printed, without the times."""
    assert factory_pass._main() == 0
    return [line.split(" ", 1)[1] for line in capsys.readouterr().out.splitlines()]


def test_a_red_main_is_repaired(
    queue: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing merges; the checks run again, then a fix is asked for, then main is green."""
    assert said(capsys) == [SKIPPED, "main: checks run again"]
    assert (FakeGitHub.reruns, FakeGitHub.made) == ((HEAD,), 1)
    assert said(capsys) == [SKIPPED, "main: fix requested"]
    assert (queue / "work" / f"heal-{HEAD[:12]}").is_dir()
    assert said(capsys) == [SKIPPED]
    monkeypatch.setattr(FakeGitHub, "state", "green")
    assert said(capsys) == ["integrate: ok", "main: green again"]
    assert FakeGitHub.reruns == (HEAD,)


def test_main_comes_after_the_branches(
    queue: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The lines keep the order of the steps."""
    monkeypatch.setattr(ci_report, "report", lambda *_arguments: ["ci: x failed"])
    monkeypatch.setattr(main_heal, "watch", lambda *_arguments: ["main: green again"])
    assert said(capsys) == [SKIPPED, "ci: x failed", "main: green again"]


def test_no_keychain(
    queue: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every step says so in its own line, without the error's text."""

    def locked() -> str:
        """A keychain that refuses."""
        raise OSError(MARKER)

    monkeypatch.setattr(github_client, "token_from_keychain", locked)
    assert said(capsys) == [SKIPPED, "ci: not recorded", "main: not checked"]
    assert not (queue / main_heal.CHECKED).exists()


def test_switched_off(tmp_path: Path) -> None:
    """The program needs neither the keychain nor GitHub."""
    command = [sys.executable, str(LOCAL_CODER / "factory_pass.py"), str(tmp_path), str(tmp_path)]
    done = subprocess.run(command, capture_output=True, text=True, check=True, timeout=30)
    assert (done.stdout.split(" ", 1)[1], done.stderr) == ("factory: off\n", "")
    assert list(tmp_path.iterdir()) == []
```

## Read only these
- `sed -n '/^def _main/,$p' scripts/local-coder/factory_pass.py`

## Boundaries
Only the listed paths. These files are protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
