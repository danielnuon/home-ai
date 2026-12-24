---
id: wp1a-read-plan
kind: feature
risk: R2
priority: 3
steps: 25
minutes: 20
data_class: public
gates: [done:lr6-review-attempt, done:vg3-verify-wiring]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp1a_read_plan.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp1a_read_plan.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wp1a_read_plan.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wp1a_read_plan.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: check what a planner task wrote

## Goal
In scripts/local-coder/task_queue.py, add `_clear` and `read_plan`: they read a planner's answer out of its patch and check it. `work_plan` holds the rules. Nothing calls them yet. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """import host_stats
import local_review
"""
new = """import diffcheck
import host_stats
import local_review
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """import verify_gates
"""
new = """import verify_gates
import work_plan
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def review_attempt(task: Task, q: Queue, log: Path, brief: dict[str, Any]) -> Outcome:
"""
new = """def _clear(text: str) -> bool:
    \"\"\"Whether the scrubber finds no secret and no personal data in ``text``.\"\"\"
    src = str(HERE.parents[1] / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from aiplatform.inference import scrubber

    return bool(scrubber.scan(text).clear)


def read_plan(step: str, patch: str, base: str) -> dict[str, Any]:
    \"\"\"Read a planner's answer out of its patch and check it; the planner's folder stays unread.

    Args:
        step: ``"requirements"`` or ``"plan"``.
        patch: The run's ``patch.diff``.
        base: The commit the planner started from; its protected list and files count.

    Returns:
        What ``work_items.store_answer`` stores for this step.

    Raises:
        AttemptFailed: The base has no protected list.
        ValueError: Another ``step``, or an answer the parser refuses; the message says what to
            change and quotes nothing.
    \"\"\"
    if step == "requirements":
        text = work_plan.created_text(patch, work_plan.REQUIREMENTS_FILE)
        return work_plan.parse_requirements(text, _clear)
    if step != "plan":
        raise ValueError("not a planner step")
    protected = _base_file(base, "config/factory/protected_paths.txt")
    if protected is None:
        raise AttemptFailed("protected list missing on the base", infra=True)
    slices = work_plan.parse_plan(
        work_plan.created_text(patch, work_plan.PLAN_FILE),
        diffcheck.load_patterns(protected),
        lambda path: _base_file(base, path) is not None,
    )
    return {"version": 1, "slices": slices}


def review_attempt(task: Task, q: Queue, log: Path, brief: dict[str, Any]) -> Outcome:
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
Create tests/aiplatform/test_wp1a_read_plan.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_wp1a_read_plan.py
"""Tests for reading a planner's answer out of its patch."""

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, patch

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

BASE = "a" * 40
RULES = "config/factory/protected_paths.txt"


def requirements(**changes: Any) -> str:
    """The patch of a requirements task; ``changes`` replaces fields of a good answer."""
    return patch(tq.work_plan.REQUIREMENTS_FILE, json.dumps(REQUIREMENTS | changes))


def plan() -> str:
    """The patch of a plan task with one good slice."""
    return patch(tq.work_plan.PLAN_FILE, json.dumps({"version": 1, "slices": [CODE]}))


def on_base(monkeypatch: pytest.MonkeyPatch, files: dict[str, str]) -> None:
    """Make the base commit hold exactly these files."""

    def base_file(base: str, path: str) -> str | None:
        assert base == BASE
        return files.get(path)

    monkeypatch.setattr(tq, "_base_file", base_file)


def test_good_requirements_come_back_unchanged() -> None:
    """The parsed answer is what the planner wrote."""
    assert tq.read_plan("requirements", requirements(), BASE) == REQUIREMENTS


def test_requirements_with_another_key() -> None:
    """The parser's advice comes out, so the retry can use it."""
    with pytest.raises(ValueError, match="needs exactly the keys"):
        tq.read_plan("requirements", requirements(extra=1), BASE)


def test_requirements_with_an_address_are_refused() -> None:
    """The real scrubber reads the text: a mail address must not reach a public spec."""
    with pytest.raises(ValueError) as caught:
        tq.read_plan("requirements", requirements(title="Mail person@corp.test"), BASE)
    assert "corp" not in str(caught.value)


def test_the_scrubber_works_without_the_repository_on_the_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The queue runs outside the repository's own environment and finds the scrubber itself."""
    src = str(_PATH.parents[2] / "src")
    monkeypatch.setattr(tq.sys, "path", [entry for entry in tq.sys.path if entry != src])
    assert tq._clear("Count open notes")
    assert not tq._clear("Mail person@corp.test")
    assert tq.sys.path.count(src) == 1


def test_a_good_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    """A plan is checked against the base's files and protected list."""
    on_base(monkeypatch, {RULES: "config/", "src/aiplatform/vault/notes.py": "text"})
    answer = tq.read_plan("plan", plan(), BASE)
    assert sorted(answer) == ["slices", "version"]
    assert answer["version"] == 1
    assert [found["file"] for found in answer["slices"]] == [CODE["file"]]


def test_a_plan_for_a_protected_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """The base's protected list counts, not one the planner chose."""
    files = {RULES: "src/aiplatform/vault/", "src/aiplatform/vault/notes.py": "text"}
    on_base(monkeypatch, files)
    with pytest.raises(ValueError, match=r"^slice 1: "):
        tq.read_plan("plan", plan(), BASE)


def test_a_plan_that_reads_a_file_the_base_lacks(monkeypatch: pytest.MonkeyPatch) -> None:
    """A file to read must be on the base."""
    on_base(monkeypatch, {RULES: "config/"})
    with pytest.raises(ValueError, match=r"^slice 1: "):
        tq.read_plan("plan", plan(), BASE)


def test_no_protected_list(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without the list nothing is accepted, and that isn't the planner's fault."""
    on_base(monkeypatch, {"src/aiplatform/vault/notes.py": "text"})
    with pytest.raises(tq.AttemptFailed) as caught:
        tq.read_plan("plan", plan(), BASE)
    assert caught.value.infra
    assert caught.value.note == "protected list missing on the base"


def test_another_step() -> None:
    """Only the two planner steps have an answer to read."""
    with pytest.raises(ValueError, match=r"^not a planner step$"):
        tq.read_plan("code", requirements(), BASE)
```

## Read only these
- `sed -n '/^def _base_file(/,/^def _needs_preflight(/p' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
