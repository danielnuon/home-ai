---
id: mh1-next-step
kind: feature
risk: R2
priority: 3
steps: 25
minutes: 20
data_class: public
gates: [done:hl5-limits-ok]
allowed_paths:
  - scripts/local-coder/main_heal.py
  - tests/aiplatform/test_mh1_next_step.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh1_next_step.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/main_heal.py tests/aiplatform/test_mh1_next_step.py
  - ruff format --check scripts/local-coder/main_heal.py tests/aiplatform/test_mh1_next_step.py
  - mypy --follow-imports=silent scripts/local-coder/main_heal.py
  - pydoclint scripts/local-coder/main_heal.py
---
# Heal main: what to do next

## Goal
Write the bodies of `red_stretch` and `next_step` in scripts/local-coder/main_heal.py, exactly as their docstrings say. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/main_heal.py")
text = path.read_text()
old = """    _ = rows
    _not_written("mh1-next-step")
"""
new = """    red: list[str] = []
    for commit, _parent, state in rows:
        if state != "red":
            break
        red.append(commit)
    return tuple(reversed(red))
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    _ = case, state, head, first, jobs, allowed, overdue
    _not_written("mh1-next-step")
"""
new = """    step = None if case is None else case["step"]
    if state == "green":
        return "wait" if case is None else "close"
    if state == "pending":
        if case is None or (step == "waiting" and case["head"] != head):
            return "watch"
        return "park" if overdue and step not in ("fix", "parked") else "wait"
    if case is None or step == "waiting" or case["first"] != first:
        return "rerun"
    if step in ("fix", "parked"):
        return "wait"
    return _after_rerun(jobs, allowed)


def _after_rerun(jobs: Sequence[str], allowed: bool) -> str:
    \"\"\"``"fix"`` when a work item can repeat every job that failed twice, else ``"park"``.\"\"\"
    import work_plan

    known = bool(jobs) and all(job in work_plan.CI_JOBS for job in jobs)
    return "fix" if allowed and known else "park"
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
Create tests/aiplatform/test_mh1_next_step.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_mh1_next_step.py
"""Tests for main_heal: the red stretch of main and the next step."""

import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import main_heal  # noqa: E402

A, B, C = "a" * 40, "b" * 40, "c" * 40


def rows(*states: str) -> list[tuple[str, str, str]]:
    """Main's history, newest first, with ids that count down."""
    ids = [f"{n:040x}" for n in range(len(states), -1, -1)]
    return [(ids[i], ids[i + 1], state) for i, state in enumerate(states)]


def case(step: str, first: str = A, head: str = B) -> dict[str, str]:
    """An open case."""
    return {"first": first, "head": head, "step": step}


def ask(  # noqa: PLR0913 one switch per fact
    found: dict[str, str] | None,
    state: str,
    *,
    head: str = B,
    first: str = A,
    jobs: tuple[str, ...] = ("test",),
    allowed: bool = True,
    overdue: bool = False,
) -> str:
    """The next step, with facts that allow a fix unless a test says otherwise."""
    return main_heal.next_step(found, state, head, first, jobs, allowed, overdue)


@pytest.mark.parametrize(
    ("states", "count"),
    [
        (("red", "red", "green"), 2),
        (("red", "pending", "red"), 1),
        (("green", "red"), 0),
        (("pending", "red"), 0),
        (("red", "red", "red"), 3),
        ((), 0),
    ],
)
def test_red_stretch(states: tuple[str, ...], count: int) -> None:
    """The newest red commits, oldest first, up to the first that is not red."""
    history = rows(*states)
    newest_first = [commit for commit, _parent, _state in history[:count]]
    assert main_heal.red_stretch(history) == tuple(reversed(newest_first))


@pytest.mark.parametrize("step", main_heal.STEPS)
def test_green_closes_any_case(step: str) -> None:
    """A green main closes the case, whatever its step."""
    assert ask(case(step), "green", first="") == "close"


def test_green_without_a_case_waits() -> None:
    """A green main without a case needs nothing."""
    assert ask(None, "green", first="") == "wait"


@pytest.mark.parametrize(
    ("found", "overdue", "expected"),
    [
        (None, False, "watch"),
        (None, True, "watch"),
        (case("waiting", head=C), False, "watch"),
        (case("waiting", head=C), True, "watch"),
        (case("waiting"), False, "wait"),
        (case("waiting"), True, "park"),
        (case("rerun"), False, "wait"),
        (case("rerun"), True, "park"),
        (case("rerun", head=C), False, "wait"),
        (case("fix"), False, "wait"),
        (case("fix"), True, "wait"),
        (case("parked"), False, "wait"),
        (case("parked"), True, "wait"),
    ],
)
def test_pending(found: dict[str, str] | None, overdue: bool, expected: str) -> None:
    """While CI runs, only a case without an answer for too long parks."""
    assert ask(found, "pending", first="", overdue=overdue) == expected


@pytest.mark.parametrize("allowed", [True, False])
@pytest.mark.parametrize(
    "found",
    [
        None,
        case("waiting"),
        case("rerun", first=C),
        case("fix", first=C),
        case("parked", first=C),
    ],
)
def test_a_new_red_stretch_reruns(found: dict[str, str] | None, allowed: bool) -> None:
    """The failed jobs of a new red stretch run once more first."""
    assert ask(found, "red", allowed=allowed) == "rerun"


@pytest.mark.parametrize("head", [B, C])
@pytest.mark.parametrize("step", ["fix", "parked"])
def test_a_case_in_hand_waits(step: str, head: str) -> None:
    """A case that is being fixed or is parked waits, also when main moved on."""
    assert ask(case(step), "red", head=head) == "wait"


@pytest.mark.parametrize(
    ("jobs", "allowed", "expected"),
    [
        (("lint",), True, "fix"),
        (("test", "lint"), True, "fix"),
        ((), True, "park"),
        (("lint", "motion (1/8)"), True, "park"),
        (("lint",), False, "park"),
    ],
)
def test_red_again_after_the_rerun(jobs: tuple[str, ...], allowed: bool, expected: str) -> None:
    """Only jobs the factory can repeat are fixed, and only within the limits."""
    assert ask(case("rerun"), "red", jobs=jobs, allowed=allowed) == expected
```

## Read only these
- `sed -n '/^def red_stretch(/,/^def fix_item(/p' scripts/local-coder/main_heal.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
