---
id: mh4-watch
kind: feature
risk: R2
priority: 3
steps: 25
minutes: 20
data_class: public
depends_on: [mh3-case-file]
allowed_paths:
  - scripts/local-coder/main_heal.py
  - tests/aiplatform/test_mh4_watch.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh4_watch.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/main_heal.py tests/aiplatform/test_mh4_watch.py
  - ruff format --check scripts/local-coder/main_heal.py tests/aiplatform/test_mh4_watch.py
  - mypy --follow-imports=silent scripts/local-coder/main_heal.py
  - pydoclint scripts/local-coder/main_heal.py
---
# Heal main: one look

## Goal
Write the body of `watch`, the last stub, in scripts/local-coder/main_heal.py, exactly as the docstrings say. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/main_heal.py")
text = path.read_text()
old = """from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, NoReturn
"""
new = """from datetime import datetime, timedelta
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
old = """    _ = queue, tools, now
    _not_written("mh4-watch")
"""
new = """    switch = queue / SWITCH
    if switch.is_symlink() or not switch.is_file():
        return []
    try:
        line = _look(queue, tools, now)
        _mark_checked(queue, now)
    except Exception:  # noqa: BLE001 (attention.py tells the Owner when no look works any more)
        return ["main: not checked"]
    return [line] if line else []


def _mark_checked(queue: Path, now: datetime) -> None:
    \"\"\"Set the time of :data:`CHECKED` to ``now``.\"\"\"
    _heal_folder(queue)
    flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW
    handle = os.open(queue / CHECKED, flags, 0o600)
    try:
        os.utime(handle, (now.timestamp(), now.timestamp()))
    finally:
        os.close(handle)


def _look(queue: Path, tools: Tools, now: datetime) -> str:
    \"\"\"Read ``main``, choose the next step and take it; the line to log, or nothing.\"\"\"
    import heal

    rows = tools.history()
    head, _parent, state = rows[0]
    case = read_case(queue)
    red = state == "red"
    jobs = tools.failed_jobs(head) if red else []
    signature = heal.signature("main", ",".join(jobs)) if red else ""
    first = _first(rows, case) if red else ""
    allowed = heal.limits_ok(past_cases(queue), signature, now)
    since = _time(case["since"]) if case else None
    overdue = since is not None and now - since > DEADLINE
    step = next_step(case, state, head, first, jobs, allowed, overdue)
    facts = {"signature": signature, "head": head, "jobs": list(jobs)}
    if step == "wait":
        return ""
    if step in ("watch", "rerun"):
        return _open(queue, tools, now, case, {"first": first or head, **facts})
    if case is None:
        raise ValueError("no case to act on")
    if step == "close":
        close_case(queue, case, now)
        return "" if case["step"] == "waiting" else "main: green again"
    changed = {**case, **(facts if red else {"head": head}), "since": now.isoformat()}
    if step == "fix" and _fix_requested(queue, case["first"], jobs):
        save_case(queue, {**changed, "step": "fix"})
        return "main: fix requested"
    save_case(queue, {**changed, "step": "parked"})
    return "main: needs the Owner"


def _first(rows: Sequence[tuple[str, str, str]], case: Mapping[str, Any] | None) -> str:
    \"\"\"The oldest commit of the red stretch, or the case's own while nothing since was green.\"\"\"
    if case is not None and case["step"] != "waiting":
        for commit, _parent, state in rows:
            if state == "green":
                break
            if commit == case["first"]:
                return commit
        else:
            return str(case["first"])
    return red_stretch(rows)[0]


def _open(
    queue: Path,
    tools: Tools,
    now: datetime,
    case: Mapping[str, Any] | None,
    facts: Mapping[str, Any],
) -> str:
    \"\"\"Open a new case: a red one closes the old case and runs the failed jobs again.\"\"\"
    red = bool(facts["signature"])
    if red and case is not None:
        close_case(queue, case, now)
    times = {"opened": now.isoformat(), "since": now.isoformat()}
    save_case(queue, {"version": 1, **facts, **times, "step": "rerun" if red else "waiting"})
    if not red:
        return ""
    try:
        tools.rerun(facts["head"])
    except Exception:  # noqa: BLE001 (a main that is still red at the next look is really broken)
        return "main: rerun refused"
    return "main: checks run again"


def _fix_requested(queue: Path, first: str, jobs: Sequence[str]) -> bool:
    \"\"\"Whether the work item is there; any failure to make it means the Owner is needed.\"\"\"
    try:
        return fix_item(queue, first, jobs)
    except Exception:  # noqa: BLE001 (the case parks instead)
        return False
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
Create tests/aiplatform/test_mh4_watch.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_mh4_watch.py
"""Tests for main_heal.watch: one look at main at a time."""

import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import main_heal  # noqa: E402
import work_items  # noqa: E402

START = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)
A, B, C, D = "a" * 40, "b" * 40, "c" * 40, "d" * 40
MARKER = "made-up-marker"


class Main:
    """A made-up main: its history, its failed jobs and the calls it got."""

    def __init__(self, queue: Path) -> None:
        """Start red on commit A with the lint job failed."""
        self.queue = queue
        self.rows = [(A, D, "red")]
        self.jobs = ["lint"]
        self.asked: list[str] = []
        self.reruns: list[tuple[str, Any]] = []
        self.broken = ""
        self.now = START

    def history(self) -> list[tuple[str, str, str]]:
        """The rows, or an error."""
        if self.broken == "history":
            raise RuntimeError(MARKER)
        return self.rows

    def failed_jobs(self, sha: str) -> list[str]:
        """The failed jobs; remembers the commit."""
        self.asked.append(sha)
        return self.jobs

    def rerun(self, sha: str) -> None:
        """Remembers the commit and the case as it was saved by then."""
        self.reruns.append((sha, main_heal.read_case(self.queue)))
        if self.broken == "rerun":
            raise RuntimeError(MARKER)

    def look(self, *rows: tuple[str, str], after: timedelta = timedelta(minutes=10)) -> list[str]:
        """One look, some time later, at these commits and states, newest first."""
        if rows:
            commits = [commit for commit, _state in rows]
            parents = [*commits[1:], D]
            states = [state for _commit, state in rows]
            self.rows = list(zip(commits, parents, states, strict=True))
        self.now += after
        tools = main_heal.Tools(self.history, self.failed_jobs, self.rerun)
        return main_heal.watch(self.queue, tools, self.now)

    def case(self) -> dict[str, Any]:
        """The open case."""
        found = main_heal.read_case(self.queue)
        assert found is not None
        return found

    def ends(self) -> list[str]:
        """How the closed cases ended."""
        path = self.queue / main_heal.CLOSED
        lines = path.read_text().splitlines() if path.exists() else []
        return [json.loads(line)["state"] for line in lines]

    def cancelled(self, first: str) -> bool:
        """Whether the work item for ``first`` was stopped."""
        folder = self.queue / "work" / f"heal-{first[:12]}"
        assert folder.is_dir()
        return (folder / work_items.CANCELLED).exists()


@pytest.fixture
def main(tmp_path: Path) -> Main:
    """A red main with the factory switched on."""
    (tmp_path / main_heal.SWITCH).touch()
    return Main(tmp_path)


@pytest.fixture
def fixing(main: Main) -> Main:
    """A main whose fix was requested."""
    assert main.look() == ["main: checks run again"]
    assert main.look() == ["main: fix requested"]
    return main


def test_switched_off_does_nothing(main: Main) -> None:
    """Without a real switch file no tool is called and nothing is written."""
    switch = main.queue / main_heal.SWITCH
    switch.rename(main.queue / "other")
    main.broken = "history"
    assert main.look() == []
    switch.symlink_to(main.queue / "other")
    assert main.look() == []
    assert not (main.queue / "heal").exists()


def test_red_to_fix_to_green(main: Main) -> None:
    """A rerun first, then one work item, then the case closes and the item stops."""
    assert main.look() == ["main: checks run again"]
    opened = main.now.isoformat()
    ((commit, saved),) = main.reruns
    assert commit == A
    assert saved == main.case()
    assert (saved["step"], saved["first"], saved["head"], saved["jobs"]) == (
        "rerun",
        A,
        A,
        ["lint"],
    )
    assert main.look() == ["main: fix requested"]
    case = main.case()
    assert (case["step"], case["opened"], case["since"]) == ("fix", opened, main.now.isoformat())
    assert main.look() == []
    assert main.case() == case
    assert not main.cancelled(A)
    assert main.look((B, "green")) == ["main: green again"]
    assert main.ends() == ["cleared"]
    assert main.cancelled(A)
    assert main_heal.read_case(main.queue) is None
    assert len(main.reruns) == 1


def test_a_refused_rerun_still_opens_the_case(main: Main) -> None:
    """The next look goes on as if the jobs had run again."""
    main.broken = "rerun"
    assert main.look() == ["main: rerun refused"]
    assert main.case()["step"] == "rerun"
    assert main.look() == ["main: fix requested"]


def test_green_after_the_rerun_was_flaky(main: Main) -> None:
    """Red, pending, green needs no fix."""
    assert main.look() == ["main: checks run again"]
    assert main.look((A, "pending")) == []
    assert main.look((A, "green")) == ["main: green again"]
    assert main.ends() == ["flaky"]
    assert not (main.queue / "work").exists()


def test_a_long_red_stretch_stays_one_case(fixing: Main) -> None:
    """A pending commit in between, or a first commit out of sight, starts no new case."""
    case = fixing.case()
    assert fixing.look((C, "red"), (B, "pending"), (A, "red")) == []
    assert fixing.look((D, "red"), (C, "red")) == []
    assert fixing.case() == case
    assert not fixing.cancelled(A)


@pytest.mark.parametrize(
    "rows",
    [
        [(C, "red"), (B, "green"), (A, "red")],
        [(C, "red"), (A, "green")],
    ],
)
def test_red_again_after_green_is_a_new_case(fixing: Main, rows: list[tuple[str, str]]) -> None:
    """The old case closes, its item stops, and the new failure reruns first."""
    assert fixing.look(*rows) == ["main: checks run again"]
    assert fixing.ends() == ["cleared"]
    assert fixing.cancelled(A)
    assert (fixing.case()["step"], fixing.case()["first"]) == ("rerun", C)


def test_the_case_begins_at_the_oldest_red_commit(main: Main) -> None:
    """The item is named after the first red commit, not the newest."""
    assert main.look((B, "red"), (A, "red")) == ["main: checks run again"]
    assert (main.case()["first"], main.case()["head"]) == (A, B)
    assert main.reruns[0][0] == B


def test_a_job_it_cannot_repeat_parks(main: Main) -> None:
    """The case keeps where and when it began."""
    main.jobs = ["motion (1/8)"]
    main.look()
    before = main.case()
    assert main.look((B, "red"), (A, "red")) == ["main: needs the Owner"]
    changed = {"step": "parked", "head": B, "since": main.now.isoformat()}
    assert main.case() == before | changed
    assert main.look() == []
    assert main.look((C, "green")) == ["main: green again"]
    assert main.ends() == ["parked"]


def test_ci_without_an_answer_parks_after_the_deadline(main: Main) -> None:
    """Six hours count from the look that first saw this commit."""
    assert main.look((A, "pending")) == []
    assert (main.case()["step"], main.case()["first"]) == ("waiting", A)
    assert main.look(after=main_heal.DEADLINE) == []
    assert main.look((B, "pending")) == []
    assert main.look(after=main_heal.DEADLINE) == []
    assert main.look(after=timedelta(minutes=1)) == ["main: needs the Owner"]
    assert main.case()["head"] == B


def test_a_passing_commit_leaves_no_record(main: Main) -> None:
    """Pending, then green is the normal case."""
    assert main.look((A, "pending")) == []
    assert main.look((A, "green")) == []
    assert main.ends() == []
    assert main_heal.read_case(main.queue) is None
    assert main.asked == []


def test_pending_then_red_reruns(main: Main) -> None:
    """A waiting case that turns red is a new red one, and leaves no record."""
    main.look((A, "pending"))
    assert main.look((A, "red")) == ["main: checks run again"]
    assert main.ends() == []


def test_a_rerun_without_an_answer_parks(main: Main) -> None:
    """A parked case keeps the jobs that had failed."""
    main.look()
    before = main.case()
    assert main.look((A, "pending"), after=main_heal.DEADLINE) == []
    assert main.look(after=timedelta(minutes=1)) == ["main: needs the Owner"]
    assert main.case() == before | {"step": "parked", "since": main.now.isoformat()}


def test_an_item_that_cannot_be_stored_parks(main: Main, monkeypatch: pytest.MonkeyPatch) -> None:
    """A refusal and an error both need the Owner."""
    (main.queue / "work").symlink_to(main.queue / "nowhere")
    main.look()
    assert main.look() == ["main: needs the Owner"]
    main.look((B, "green"))

    def full(*_args: object) -> bool:
        """Fail as a full disk does."""
        raise OSError(MARKER)

    monkeypatch.setattr(main_heal, "fix_item", full)
    main.look((C, "red"), (B, "green"))
    assert main.look() == ["main: needs the Owner"]


def test_the_fourth_fix_of_one_failure_parks(main: Main) -> None:
    """Three fixes of the same failure in two days are enough."""
    for number in range(3):
        commit = str(number) * 40
        assert main.look((commit, "red")) == ["main: checks run again"]
        assert main.look() == ["main: fix requested"]
        assert main.look((B, "green")) == ["main: green again"]
    assert main.look((C, "red")) == ["main: checks run again"]
    assert main.look() == ["main: needs the Owner"]


def test_every_look_that_worked_is_marked(main: Main) -> None:
    """The mark's time is the time of the look, also when there was nothing to do."""
    mark = main.queue / main_heal.CHECKED
    main.look((A, "green"))
    assert mark.stat().st_mtime == main.now.timestamp()
    main.look()
    assert mark.stat().st_mtime == main.now.timestamp()


def _no_rows(main: Main) -> None:
    """GitHub names no commit at all."""
    main.rows = []


def _error(main: Main) -> None:
    """GitHub can't be reached."""
    main.broken = "history"


@pytest.mark.parametrize("fault", [_no_rows, _error])
def test_a_failed_look_says_so(main: Main, fault: Callable[[Main], None]) -> None:
    """The mark keeps its time and the line holds nothing of the error."""
    main.look((A, "green"))
    before = main.now.timestamp()
    fault(main)
    assert main.look() == ["main: not checked"]
    assert (main.queue / main_heal.CHECKED).stat().st_mtime == before
```

## Read only these
- `sed -n '/^def watch(/,$p' scripts/local-coder/main_heal.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
