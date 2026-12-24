---
id: wp8-damaged-plan
kind: feature
risk: R2
priority: 3
steps: 30
minutes: 25
data_class: public
depends_on: [wp4-export-items]
allowed_paths:
  - scripts/local-coder/work_items.py
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp8_damaged_plan.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp8_damaged_plan.py tests/aiplatform/test_wp2_step_items.py tests/aiplatform/test_wp4_export_items.py tests/aiplatform/test_work_items.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/work_items.py scripts/local-coder/task_queue.py tests/aiplatform/test_wp8_damaged_plan.py
  - ruff format --check scripts/local-coder/work_items.py scripts/local-coder/task_queue.py tests/aiplatform/test_wp8_damaged_plan.py
  - mypy --follow-imports=silent scripts/local-coder/work_items.py scripts/local-coder/task_queue.py
  - pydoclint scripts/local-coder/work_items.py
---
# Work items: one damaged plan stops no other, and the switch takes approvals back

## Goal
Two gaps that the review of the work item code found. A `plan.json` that parses but lacks a key raises KeyError and holds up every work item; `slices` in scripts/local-coder/work_items.py must treat it as no plan. And an approval stays on a branch after the Owner removes `reviews.enabled`; `step_items` in scripts/local-coder/task_queue.py must take it back. Run these two scripts:
```python
from pathlib import Path

path = Path("scripts/local-coder/work_items.py")
text = path.read_text()
old = """    except ValueError:
        return []
    return list(found["slices"])
"""
new = """        work_plan.slice_specs(folder.name, "-", found["slices"])
        work_plan.fix_spec(folder.name, 1, "-", found["slices"], [], [])
    except (ValueError, KeyError, TypeError, AttributeError):
        return []  # a plan that gives no specs would stop every item, not only its own
    return list(found["slices"])
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """    its risk is above R1 or :data:`DECIDE` is missing. A fault is logged"""
new = """    its risk is above R1 or :data:`DECIDE` is missing. Without that file a mark that was given is
    taken back, so the integrator merges no work item. A fault is logged"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        act = switch.is_file() and not switch.is_symlink()
"""
new = """        act = switch.is_file() and not switch.is_symlink()
        for task in [] if act else q.tasks():
            if task.get("work_item") and task["state"] == "review" and task.pop("review", None):
                q.save(task, "approval withdrawn")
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
Create tests/aiplatform/test_wp8_damaged_plan.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_wp8_damaged_plan.py
"""Tests that one damaged plan stops no other item, and that the Owner's switch takes back."""

import json
from typing import Any

import pytest

from tests.aiplatform import test_wp2_step_items as base
from tests.aiplatform.test_work_plan import CODE, plan

q = base.q
"""The queue with one new request."""


def without(key: str) -> dict[str, Any]:
    """A planned slice that lost one key."""
    return {name: value for name, value in plan(CODE)[0].items() if name != key}


@pytest.mark.parametrize(
    "slices",
    [
        *[[without(key)] for key in sorted(CODE)],
        [plan(CODE)[0] | {"kind": "tests"}, {}],
        ["words"],
        [None],
        None,
        7,
        {"a": 1},
    ],
)
def test_a_damaged_plan_stops_only_its_item(q: Any, slices: Any) -> None:
    """The item before it in order is damaged; the good one still gets its tasks."""
    base.built(q)
    other = q.root / base.wi.FOLDER / "a-damaged"
    other.mkdir()
    for name in (base.wi.REQUEST, base.wi.SHOWN, base.wi.REQUIREMENTS, base.wi.APPROVED):
        (other / name).write_text((q.root / base.wi.FOLDER / base.ITEM / name).read_text())
    (other / base.wi.PLAN).write_text(json.dumps({"version": 1, "slices": slices}))
    base.record(q, reverted=False)
    base.tq.step_items(q)
    assert base.wi.slices(other) == []
    assert [q.load(task_id)["state"] for task_id in base.CHAIN] == ["done"] * 4
    states = {row["id"]: row["state"] for row in base.wi.view(q.root)}
    assert states == {"a-damaged": "planning", base.ITEM: "merged"}


def test_a_plan_that_works_is_kept(q: Any) -> None:
    """The check changes nothing in it."""
    base.built(q)
    assert base.wi.slices(q.root / base.wi.FOLDER / base.ITEM) == plan(CODE)


def test_removing_the_switch_takes_the_approval_back(q: Any) -> None:
    """Once, and it comes back with the switch; a branch outside work items keeps its own."""
    base.built(q, local_review=base.APPROVES)
    switch = q.root / base.tq.DECIDE
    switch.write_text("")
    base.tq.step_items(q)
    assert base.reviews(q)[-1] == "approve"
    q.save(q.load(base.CHAIN[0]) | {"id": "plain", "work_item": "", "review": "approve"}, "made up")
    switch.unlink()
    base.tq.step_items(q)
    assert "review" not in q.load(base.CHAIN[-1])
    assert q.load("plain")["review"] == "approve"
    assert base.last_event(q)["event"] == "approval withdrawn"
    events = (q.root / "events.jsonl").read_text()
    base.tq.step_items(q)
    assert (q.root / "events.jsonl").read_text() == events
    switch.write_text("")
    base.tq.step_items(q)
    assert base.reviews(q)[-1] == "approve"
```

## Read only these
- `sed -n '/^def slices(/,/^def chain(/p' scripts/local-coder/work_items.py`
- `sed -n '/^def step_items(/,/^def _by_id(/p' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. These files are protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
