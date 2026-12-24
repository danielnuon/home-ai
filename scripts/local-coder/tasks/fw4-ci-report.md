---
id: fw4-ci-report
kind: feature
risk: R2
priority: 3
steps: 30
minutes: 25
data_class: public
depends_on: [fw2b-main-from-github]
gates: [done:wp7-failed-jobs]
allowed_paths:
  - scripts/local-coder/ci_report.py
  - scripts/local-coder/factory_pass.py
  - tests/aiplatform/test_fw4_ci_report.py
  - tests/aiplatform/test_fw2_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_fw4_ci_report.py tests/aiplatform/test_fw2_run.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/ci_report.py scripts/local-coder/factory_pass.py tests/aiplatform/test_fw4_ci_report.py tests/aiplatform/test_fw2_run.py
  - ruff format --check scripts/local-coder/ci_report.py scripts/local-coder/factory_pass.py tests/aiplatform/test_fw4_ci_report.py tests/aiplatform/test_fw2_run.py
  - mypy --follow-imports=silent scripts/local-coder/ci_report.py scripts/local-coder/factory_pass.py
  - pydoclint scripts/local-coder/ci_report.py scripts/local-coder/factory_pass.py
---
# Factory pass: tell a work item that CI failed on its branch

## Goal
Write the body of `report` in scripts/local-coder/ci_report.py, exactly as its docstring says, and let `_main` of scripts/local-coder/factory_pass.py print its lines after those of `run`. One GitHub client serves the whole pass and is made on first use. Every printed line starts with the UTC time, because one log file holds every pass; tests/aiplatform/test_fw2_run.py is changed to expect that. Run these three scripts:
```python
from pathlib import Path

path = Path("scripts/local-coder/ci_report.py")
text = path.read_text()
old = """from collections.abc import Callable
from pathlib import Path
from typing import NoReturn
"""
new = """import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def _not_written(task: str) -> NoReturn:
    \"\"\"Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    \"\"\"
    raise NotImplementedError(f"written by queue task {task}")


"""
new = """"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    _ = queue, main_green, check_state, failed_jobs
    _not_written("fw4-ci-report")
"""
new = """    switch = queue / SWITCH
    if switch.is_symlink() or not switch.is_file():
        return []
    try:
        found = _candidates(queue) if main_green() else {}
    except Exception:  # noqa: BLE001 (its text may name a token or a private path)
        return ["ci: not recorded"]
    lines = []
    for item, sha in sorted(found.items()):
        try:
            outcome = _record(queue / "work" / item, sha, check_state, failed_jobs)
        except Exception:  # noqa: BLE001 (the other items go on)
            outcome = "not recorded"
        if outcome:
            lines.append(f"ci: {item} {outcome}")
    return lines


def _candidates(queue: Path) -> dict[str, str]:
    \"\"\"The reviewed head of each work item's newest open pull request, by item.\"\"\"
    import integrator

    ledger = integrator.load_ledger(str(queue / "ledger.json"))
    merged = [merge.get("item") for merge in ledger["merges"]]
    newest: dict[str, tuple[int, str]] = {}
    for task in json.loads((queue / "status.json").read_text(encoding="utf-8"))["tasks"]:
        number = ledger["prs"].get(task["id"])
        if number is None or task["id"] in merged or not _approved(task):
            continue
        item = task["work_item"]
        newest[item] = max(newest.get(item, (0, "")), (number, task["sha"]))
    return {item: sha for item, (_number, sha) in newest.items()}


def _approved(task: dict[str, Any]) -> bool:
    \"\"\"Whether a task is the approved branch of a work item, with a commit and a safe name.\"\"\"
    if task.get("state") != "review" or task.get("review") != "approve":
        return False
    wanted = {"sha": "[0-9a-f]{40}", "work_item": "[a-z0-9][a-z0-9-]{0,39}"}
    return all(re.fullmatch(form, str(task.get(key))) for key, form in wanted.items())


def _record(
    folder: Path,
    sha: str,
    check_state: Callable[[str], str],
    failed_jobs: Callable[[str], list[str]],
) -> str:
    \"\"\"Bring one item's :data:`CI` up to date; the end of its line, or nothing.\"\"\"
    import work_items
    import work_plan

    if any(path.is_symlink() or not path.is_dir() for path in (folder.parent, folder)):
        return ""
    try:
        text = work_items.read_file(folder / CI) or ""
        known = work_plan.read_object(text, ("version", "sha", "jobs"))
    except ValueError:
        known = {}
    state = check_state(sha)
    if state == "failure":
        jobs = failed_jobs(sha) or [OTHER]
    elif state == "success" and known.get("sha") == sha:
        jobs = []
    else:
        return ""
    wanted = {"version": 1, "sha": sha, "jobs": jobs}
    if known == wanted:
        return ""
    work_items.write_file(folder / CI, json.dumps(wanted) + "\\n")
    return "failed" if jobs else "passed"
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

```python
from pathlib import Path

path = Path("scripts/local-coder/factory_pass.py")
text = path.read_text()
old = """import contextlib
import json
"""
new = """import contextlib
import datetime
import functools
import json
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def _main() -> int:
    \"\"\"One pass on the queue folder and the checkout given as the two arguments.\"\"\"
    import github_client
"""
new = """def _say(lines: Sequence[str]) -> None:
    \"\"\"Log each line after the time, because the log is one file for every pass.\"\"\"
    for line in lines:
        print(datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"), line)  # noqa: T201


def _main() -> int:
    \"\"\"One pass on the queue folder and the checkout given as the two arguments.\"\"\"
    import ci_report
    import github_client
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    def main_green() -> bool:
        \"\"\"Ask GitHub, because the checkout may be behind ``main``.\"\"\"
        token = github_client.token_from_keychain()
        github = github_client.GitHub(REPO, token, github_client.urllib_transport)
        return github.check_state(github.main_sha()) == "success"
"""
new = """    @functools.cache
    def github() -> github_client.GitHub:
        \"\"\"Made on first use: a pass that is switched off never reads the keychain.\"\"\"
        token = github_client.token_from_keychain()
        return github_client.GitHub(REPO, token, github_client.urllib_transport)

    def main_green() -> bool:
        \"\"\"Ask GitHub, because the checkout may be behind ``main``.\"\"\"
        return github().check_state(github().main_sha()) == "success"

    def check_state(sha: str) -> str:
        \"\"\"The state of the ``ci`` check on a branch's commit.\"\"\"
        return github().check_state(sha)

    def failed_jobs(sha: str) -> list[str]:
        \"\"\"The CI jobs that failed on a branch's commit.\"\"\"
        return github().failed_jobs(sha)
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    for line in lines:
        print(line)  # noqa: T201
    return 0
"""
new = """    _say(lines)
    _say(ci_report.report(queue, main_green, check_state, failed_jobs))
    return 0
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

```python
from pathlib import Path

path = Path("tests/aiplatform/test_fw2_run.py")
text = path.read_text()
old = """from collections.abc import Callable, Sequence
from pathlib import Path
"""
new = """from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from pathlib import Path
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """@pytest.fixture
def bench("""
new = """def said(out: str) -> list[str]:
    \"\"\"The printed lines without the UTC time that each must start with.\"\"\"
    rows = [line.split(" ", 1) for line in out.splitlines()]
    assert all(datetime.fromisoformat(row[0]).utcoffset() == timedelta(0) for row in rows)
    return [row[1] for row in rows]


@pytest.fixture
def bench("""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    assert (done.stdout, done.stderr) == ("factory: off\\n", "")
"""
new = """    assert (said(done.stdout), done.stderr) == (["factory: off"], "")
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    (tmp_path / "commit").write_text(INSTALLED + "\\n")
"""
new = """    (tmp_path / "commit").write_text(INSTALLED + "\\n")
    (bench.queue / "status.json").write_text('{"tasks": []}')
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    assert capsys.readouterr().out.splitlines() == [line, "validate: ok"]
"""
new = """    assert said(capsys.readouterr().out) == [line, "validate: ok"]
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    assert (shown.out, shown.err) == ("integrate: ok\\nvalidate: failed\\n", "")
"""
new = """    assert (said(shown.out), shown.err) == (["integrate: ok", "validate: failed"], "")
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    assert capsys.readouterr().out == "integrate: ok\\n"
"""
new = """    assert said(capsys.readouterr().out) == ["integrate: ok"]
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
Create tests/aiplatform/test_fw4_ci_report.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_fw4_ci_report.py
"""Tests that a work item learns whether CI failed on its branch."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import ci_report  # noqa: E402
import factory_pass  # noqa: E402
import github_client  # noqa: E402
import integrator  # noqa: E402
import validator  # noqa: E402
import work_items  # noqa: E402

OLD, NEW = "a" * 40, "b" * 40
MARKER = "made-up-marker"
FAILED, PASSED = "ci: idea failed", "ci: idea passed"


def task(name: str = "idea-c1", item: object = "idea", sha: object = OLD, **more: Any) -> Any:
    """One approved task of a work item."""
    approved = {"id": name, "state": "review", "review": "approve"}
    return approved | {"sha": sha, "work_item": item} | more


class Bench:
    """A switched-on queue with one approved branch, and a GitHub that remembers its calls."""

    def __init__(self, root: Path) -> None:
        """One item, whose branch has pull request 5 and failed one job."""
        self.queue = root / "queue"
        self.folder = self.queue / "work" / "idea"
        self.folder.mkdir(parents=True)
        self.file = self.folder / ci_report.CI
        (self.queue / ci_report.SWITCH).touch()
        self.calls: list[tuple[str, ...]] = []
        self.green: Any = True
        self.states: dict[str, str] = {OLD: "failure", NEW: "failure"}
        self.jobs: dict[str, Any] = {OLD: ["test"], NEW: ["test"]}
        self.store([task()], {"idea-c1": 5})

    def store(self, tasks: Any, prs: dict[str, int], merged: str = "") -> None:
        """Write the status file and the ledger."""
        merges = [{"item": merged}] if merged else []
        ledger = {"version": 1, "merges": merges, "seeded": [], "prs": prs}
        (self.queue / "status.json").write_text(json.dumps({"tasks": tasks}))
        (self.queue / "ledger.json").write_text(json.dumps(ledger))

    def main_green(self) -> bool:
        """Whether main is green, or the error it was given."""
        self.calls.append(("green",))
        if isinstance(self.green, Exception):
            raise self.green
        return bool(self.green)

    def check_state(self, sha: str) -> str:
        """The state of a commit."""
        self.calls.append(("state", sha))
        return self.states[sha]

    def failed_jobs(self, sha: str) -> list[str]:
        """The failed jobs of a commit, or the error it was given."""
        self.calls.append(("jobs", sha))
        if isinstance(self.jobs[sha], Exception):
            raise self.jobs[sha]
        return list(self.jobs[sha])

    def run(self) -> list[str]:
        """One report."""
        return ci_report.report(self.queue, self.main_green, self.check_state, self.failed_jobs)

    def saved(self) -> Any:
        """What the item's file says."""
        return json.loads(self.file.read_text())


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    """A fresh bench."""
    return Bench(tmp_path)


@pytest.mark.parametrize("link", [False, True])
def test_switched_off_asks_nothing(bench: Bench, tmp_path: Path, link: bool) -> None:
    """No switch, or a link in its place."""
    switch = bench.queue / ci_report.SWITCH
    switch.unlink()
    if link:
        (tmp_path / "real").touch()
        switch.symlink_to(tmp_path / "real")
    assert (bench.run(), bench.calls) == ([], [])


def test_a_red_main_ends_the_look(bench: Bench) -> None:
    """The branch may not be to blame."""
    bench.green = False
    assert (bench.run(), bench.calls) == ([], [("green",)])


def test_a_failure_is_recorded_once(bench: Bench) -> None:
    """The queue can read it, and a second pass leaves the file alone."""
    assert bench.run() == [FAILED]
    assert bench.saved() == {"version": 1, "sha": OLD, "jobs": ["test"]}
    assert work_items.failed_jobs(bench.folder, OLD) == ["test"]
    assert [path.name for path in bench.folder.iterdir()] == [ci_report.CI]
    before = bench.file.stat()
    assert bench.run() == []
    after = bench.file.stat()
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)


def test_a_failure_without_a_job(bench: Bench) -> None:
    """No single job is to blame."""
    bench.jobs[OLD] = []
    assert bench.run() == [FAILED]
    assert bench.saved()["jobs"] == [ci_report.OTHER]


def test_a_new_head_replaces_the_file(bench: Bench) -> None:
    """The file is always about the newest commit."""
    bench.run()
    bench.store([task(sha=NEW)], {"idea-c1": 5})
    assert bench.run() == [FAILED]
    assert bench.saved()["sha"] == NEW


@pytest.mark.parametrize("state", ["success", "pending", "missing"])
def test_nothing_to_say(bench: Bench, state: str) -> None:
    """Without a failure on this commit there is nothing to take back."""
    bench.states[OLD] = state
    assert bench.run() == []
    assert not bench.file.exists()
    bench.file.write_text(json.dumps({"version": 1, "sha": NEW, "jobs": ["test"]}))
    assert bench.run() == []
    assert bench.saved()["sha"] == NEW


def test_a_rerun_that_passed(bench: Bench) -> None:
    """The failure is taken back, once; one that runs again is not."""
    bench.run()
    bench.states[OLD] = "pending"
    assert bench.run() == []
    assert bench.saved()["jobs"] == ["test"]
    bench.states[OLD] = "success"
    assert bench.run() == [PASSED]
    assert bench.saved() == {"version": 1, "sha": OLD, "jobs": []}
    assert bench.run() == []


@pytest.mark.parametrize("backwards", [False, True])
def test_the_newest_pull_request_counts(bench: Bench, backwards: bool) -> None:
    """A fix has a newer pull request than the branch it fixes."""
    tasks = [task(), task("idea-f1", sha=NEW)]
    bench.store(tasks[::-1] if backwards else tasks, {"idea-c1": 9, "idea-f1": 10})
    assert bench.run() == [FAILED]
    assert bench.saved()["sha"] == NEW
    assert ("state", OLD) not in bench.calls


@pytest.mark.parametrize(
    "skipped",
    [
        task(state="pending"),
        task(review="changes"),
        task("no-pr"),
        task(item=None),
        task(item="../x"),
        task(item="idea\n"),
        task(item="a" * 41),
        task(sha=OLD[1:]),
        task(sha=OLD.upper()),
        task(sha=None),
        {"id": "idea-c1"},
    ],
)
def test_other_tasks_are_skipped(bench: Bench, skipped: Any) -> None:
    """GitHub is not asked about them."""
    bench.store([skipped], {"idea-c1": 5})
    assert (bench.run(), bench.calls) == ([], [("green",)])


def test_a_merged_branch_is_skipped(bench: Bench) -> None:
    """Its CI is history."""
    bench.store([task()], {"idea-c1": 5}, merged="idea-c1")
    assert (bench.run(), bench.calls) == ([], [("green",)])


@pytest.mark.parametrize("kind", ["missing", "file", "link", "linked work"])
def test_only_real_folders(bench: Bench, tmp_path: Path, kind: str) -> None:
    """Nothing is written through a link."""
    outside = tmp_path / "outside"
    (outside / "idea").mkdir(parents=True)
    bench.folder.rmdir()
    if kind == "file":
        bench.folder.touch()
    elif kind == "link":
        bench.folder.symlink_to(outside / "idea")
    elif kind == "linked work":
        bench.folder.parent.rmdir()
        bench.folder.parent.symlink_to(outside)
    assert bench.run() == []
    assert list((outside / "idea").iterdir()) == []


def test_a_link_is_replaced(bench: Bench, tmp_path: Path) -> None:
    """It counts as absent, and what it points at keeps its text."""
    outside = tmp_path / "outside"
    outside.write_text(json.dumps({"version": 1, "sha": OLD, "jobs": ["test"]}))
    before = outside.read_text()
    bench.file.symlink_to(outside)
    assert bench.run() == [FAILED]
    assert (outside.read_text(), bench.file.is_symlink()) == (before, False)
    assert bench.saved()["jobs"] == ["test"]


def test_a_malformed_file_counts_as_absent(bench: Bench) -> None:
    """A pass that is green has nothing to take back; a red one repairs it."""
    bench.file.write_text("[")
    bench.states[OLD] = "success"
    assert bench.run() == []
    bench.states[OLD] = "failure"
    assert bench.run() == [FAILED]
    assert bench.saved()["jobs"] == ["test"]


def test_one_item_that_fails_stops_no_other(bench: Bench) -> None:
    """The lines are in the order of the items and hold no error text."""
    (bench.queue / "work" / "alpha").mkdir()
    bench.store([task(), task("alpha-c1", "alpha", NEW)], {"idea-c1": 5, "alpha-c1": 6})
    bench.jobs[NEW] = RuntimeError(MARKER)
    assert bench.run() == ["ci: alpha not recorded", FAILED]


@pytest.mark.parametrize("kind", ["main", "status", "ledger"])
def test_a_look_that_fails(bench: Bench, kind: str) -> None:
    """One line, without the error's text."""
    if kind == "main":
        bench.green = RuntimeError(MARKER)
    else:
        (bench.queue / f"{kind}.json").write_text(MARKER)
    assert bench.run() == ["ci: not recorded"]


def test_the_pass_reports_after_merging(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The program asks GitHub about the branch, through one client."""
    made: list[str] = []

    class FakeGitHub:
        """A green main and a branch that failed."""

        def __init__(self, repo: str, token: str, transport: object) -> None:
            """Remember that a client was made."""
            assert transport is github_client.urllib_transport
            made.append(f"{repo} {token}")

        main_sha = staticmethod(lambda: "c" * 40)
        failed_jobs = staticmethod(bench.failed_jobs)

        def check_state(self, sha: str) -> str:
            """Only the branch failed."""
            return bench.states.get(sha, "success")

    monkeypatch.setattr(sys, "argv", ["factory_pass", str(bench.queue), str(bench.queue)])
    monkeypatch.setattr(github_client, "GitHub", FakeGitHub)
    monkeypatch.setattr(github_client, "token_from_keychain", lambda: MARKER)
    monkeypatch.setattr(integrator, "main", lambda _arguments: 0)
    monkeypatch.setattr(validator, "COMMIT_FILE", str(bench.queue / "none"))
    assert factory_pass._main() == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line.split(" ", 1)[1] for line in lines] == ["integrate: ok", FAILED]
    assert made == [f"{factory_pass.REPO} {MARKER}"]
    assert bench.saved()["jobs"] == ["test"]
```

## Read only these
- `sed -n '/^def report/,$p' scripts/local-coder/ci_report.py`
- `sed -n '/^def _main/,$p' scripts/local-coder/factory_pass.py`

## Boundaries
Only the listed paths. These files are protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
