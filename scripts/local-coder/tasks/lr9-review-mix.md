---
id: lr9-review-mix
kind: feature
risk: R2
priority: 3
steps: 30
minutes: 25
data_class: public
depends_on: []
allowed_paths:
  - scripts/local-coder/local_review.py
  - scripts/local-coder/review_job.py
  - tests/aiplatform/test_lr9_review_mix.py
  - tests/aiplatform/test_factory_contracts.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr9_review_mix.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_lr1_candidates.py
  - ruff check scripts/local-coder/local_review.py scripts/local-coder/review_job.py tests/aiplatform/test_lr9_review_mix.py tests/aiplatform/test_factory_contracts.py
  - ruff format --check scripts/local-coder/local_review.py scripts/local-coder/review_job.py tests/aiplatform/test_lr9_review_mix.py tests/aiplatform/test_factory_contracts.py
  - mypy --follow-imports=silent scripts/local-coder/local_review.py scripts/local-coder/review_job.py
  - pydoclint scripts/local-coder/local_review.py
---
# Local reviews: good and bad branches take turns

## Goal
A review night takes the branches with known defects first. There are over 150 of them, so no good branch is ever reviewed, and a reviewer that calls everything bad would look perfect. The first script lets the two groups take turns in scripts/local-coder/local_review.py. The second asks for the verdict after the findings in scripts/local-coder/review_job.py. The third updates the one pin that covers the changed docstring; the change to that contract is intended. Run all three:
```python
from pathlib import Path

path = Path("scripts/local-coder/local_review.py")
text = path.read_text()
old = """from pathlib import Path
from typing import Any
"""
new = """from itertools import zip_longest
from pathlib import Path
from typing import Any
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    Order: ids whose frontier verdict is ``fix`` or ``rejected`` first, then other ids in
    ``frontier``, then the rest; within each group the newest ``updated`` first, then by id.
    Known defects come first because they are rare and the catch rate depends on them.
"""
new = """    Order: ids whose frontier verdict is ``fix`` or ``rejected`` and other ids in ``frontier``
    take turns, then the rest; within each group the newest ``updated`` first, then by id. The
    group with fewer pending or running reviews goes first, and on a tie the one with known
    defects. A reviewer that calls every branch bad would catch every defect, so its false
    alarms on good branches have to be counted in the same nights.
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    # Calculate room: MAX_OPEN minus review tasks that are pending or running
    open_count = sum(
        1 for t in tasks if t.get("job") == "review" and t.get("state") in ("pending", "running")
    )
    room = max(0, MAX_OPEN - open_count)
"""
new = """    # Calculate room: MAX_OPEN minus review tasks that are pending or running
    under_review = [
        t.get("reviews")
        for t in tasks
        if t.get("job") == "review" and t.get("state") in ("pending", "running")
    ]
    room = max(0, MAX_OPEN - len(under_review))
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    # Sort with three stable sorts: by id, then by updated desc, then by group
    # Group: fix/rejected=0, other frontier=1, rest=2
    def _group(t: Mapping[str, Any]) -> int:
        tid = t.get("id", "")
        f = frontier.get(tid)
        if f is not None:
            verdict = f.get("verdict", "")
            if verdict in ("fix", "rejected"):
                return 0
            return 1
        return 2

    qualified.sort(key=lambda t: t.get("id", ""))
    qualified.sort(key=lambda t: str(t.get("updated") or ""), reverse=True)
    qualified.sort(key=_group)

    return [t.get("id", "") for t in qualified[:room]]
"""
new = """    # Two stable sorts: by id, then by updated, newest first
    qualified.sort(key=lambda t: t.get("id", ""))
    qualified.sort(key=lambda t: str(t.get("updated") or ""), reverse=True)

    def _group(tid: Any) -> str:
        if tid not in frontier:
            return "rest"
        return "good" if frontier[tid].get("verdict") == "as_is" else "bad"

    waiting: dict[str, list[str]] = {"bad": [], "good": [], "rest": []}
    for t in qualified:
        waiting[_group(t.get("id", ""))].append(t.get("id", ""))
    busy = [_group(tid) for tid in under_review]
    first, second = ("good", "bad") if busy.count("bad") > busy.count("good") else ("bad", "good")
    turns = zip_longest(waiting[first], waiting[second])
    mixed = [tid for pair in turns for tid in pair if tid is not None]
    return [*mixed, *waiting["rest"]][:room]
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

```python
from pathlib import Path

path = Path("scripts/local-coder/review_job.py")
text = path.read_text()
old = """block with the keys `verdict` ("approve" or "changes"), `findings` (`file`,
`line`, `severity` "blocking" or "minor", `why`) and `probes` (`name` starting
`test_`, `code` with one test function and its imports). "approve" may carry only minor
findings.

Limits;"""
new = """block with the keys `verdict` ("approve" or "changes"), `findings` (`file`,
`line`, `severity` "blocking" or "minor", `why`) and `probes` (`name` starting
`test_`, `code` with one test function and its imports). "approve" may carry only minor
findings. Write `findings` and `probes` first and `verdict` as the last key, so that the verdict
follows from them.

Limits;"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

```python
from pathlib import Path

path = Path("tests/aiplatform/test_factory_contracts.py")
text = path.read_text()
old = """    "local_review": "93227492a1a42def","""
new = """    "local_review": "380b40ea116ec6e5","""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_lr9_review_mix.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_lr9_review_mix.py
"""Tests that a review night holds good and bad branches (lr9)."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr
import review_job

VERDICTS = {"bad1": "fix", "bad2": "rejected", "bad3": "fix", "good1": "as_is", "good2": "as_is"}
FRONTIER = {tid: {"id": tid, "verdict": found} for tid, found in VERDICTS.items()}


def branch(tid: str, updated: str = "2026-01-01") -> dict[str, Any]:
    """A finished code task that may be reviewed."""
    return {
        "id": tid,
        "job": "code",
        "data_class": "public",
        "branch": f"local/{tid}",
        "state": "review",
        "updated": updated,
    }


def review(tid: str, state: str = "running") -> dict[str, Any]:
    """A review task of ``tid``."""
    return {"id": review_job.review_id(tid), "job": "review", "state": state, "reviews": tid}


ALL = [branch(tid) for tid in ("new1", "good2", "good1", "bad3", "bad2", "bad1")]


def test_the_groups_take_turns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Known defects first, the longer group's remainder next, unjudged branches last."""
    monkeypatch.setattr(lr, "MAX_OPEN", 9)
    assert lr.candidates(ALL, FRONTIER) == ["bad1", "good1", "bad2", "good2", "bad3", "new1"]


def test_an_empty_queue_starts_one_of_each() -> None:
    """Two reviews run at once."""
    assert lr.candidates(ALL, FRONTIER) == ["bad1", "good1"]


@pytest.mark.parametrize("state", ["pending", "running"])
@pytest.mark.parametrize(
    ("busy", "chosen"), [("bad1", "good1"), ("good1", "bad1"), ("new1", "bad1")]
)
def test_the_free_place_goes_to_the_other_group(state: str, busy: str, chosen: str) -> None:
    """A long night stays balanced, whichever review ends first."""
    assert lr.candidates([*ALL, review(busy, state)], FRONTIER) == [chosen]


def test_a_finished_review_does_not_count() -> None:
    """Only reviews that are pending or running take a side."""
    assert lr.candidates([*ALL, review("bad1", "done")], FRONTIER) == ["bad2", "good1"]


def test_one_group_alone_fills_the_night() -> None:
    """Nothing waits for a group that has run out."""
    tasks = [branch("bad1"), branch("bad2"), review("bad3")]
    assert lr.candidates(tasks, FRONTIER) == ["bad1"]


def test_newest_first_within_a_group(monkeypatch: pytest.MonkeyPatch) -> None:
    """The order inside a group is unchanged."""
    monkeypatch.setattr(lr, "MAX_OPEN", 9)
    tasks = [
        branch("bad1"),
        branch("bad3", "2026-01-03"),
        branch("good1"),
        branch("good2", "2026-01-02"),
    ]
    assert lr.candidates(tasks, FRONTIER) == ["bad3", "good2", "bad1", "good1"]


def test_the_verdict_is_asked_for_last() -> None:
    """Asked first, the model decides before it has written down what it found."""
    text = " ".join(review_job.review_spec("abc", "a" * 40, "T", "body", "ok").split())
    assert "`findings` and `probes` first and `verdict` as the last key" in text
```

## Read only these
- `sed -n '/^def candidates/,/^def verdict_text/p' scripts/local-coder/local_review.py`

## Boundaries
Only the listed paths. These files are protected: an independent reviewer reads every line. In tests/aiplatform/test_factory_contracts.py change only the one pin the script changes, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
