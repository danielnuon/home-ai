---
id: lr1c-disqualify-tests
kind: tests
risk: R1
priority: 1
steps: 25
minutes: 20
data_class: public
depends_on: [lr2b-read-review-faults]
allowed_paths:
  - tests/aiplatform/test_lr1_candidates.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr1_candidates.py
  - ruff check tests/aiplatform/test_lr1_candidates.py
  - ruff format --check tests/aiplatform/test_lr1_candidates.py
---
# Local reviewer: ten tests that never run

## Goal
In tests/aiplatform/test_lr1_candidates.py the ten cases that rule a task out are in a list that nothing calls, and `test_disqualify_cases` is switched off with `__test__ = False`. So none of them runs. Make them one parametrized test with an id per case. Run this script:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_lr1_candidates.py")
text = path.read_text()
old = '''test_disqualify_cases.__test__ = False  # prevent pytest from collecting as test


def _make_disqualify_tests() -> list[tuple[str, dict[str, object]]]:
    """Generate parametrized test cases."""
    return [
        ("data_class_internal", {"data_class": "internal"}),
        ("data_class_none", {"data_class": None}),
        ("was_private", {"was_private": True}),
        ("branch_none", {"branch": None}),
        ("state_blocked", {"state": "blocked"}),
        ("state_done_no_frontier", {"state": "done"}),
        ("state_cancelled_no_frontier", {"state": "cancelled"}),
        ("job_draft", {"job": "draft"}),
        ("local_review_no_sha", {"local_review": {"sha": "abc"}}),
        ("local_review_own_sha", {"local_review": {"sha": "xyz"}, "sha": "xyz"}),
    ]


'''
new = ''''''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''def test_disqualify_cases(case: str, over: dict[str, object]) -> None:
    """Parametrized disqualifying cases."""
'''
new = '''@pytest.mark.parametrize(
    ("case", "over"),
    [
        ("data_class_internal", {"data_class": "internal"}),
        ("data_class_none", {"data_class": None}),
        ("was_private", {"was_private": True}),
        ("branch_none", {"branch": None}),
        ("state_blocked", {"state": "blocked"}),
        ("state_done_no_frontier", {"state": "done"}),
        ("state_cancelled_no_frontier", {"state": "cancelled"}),
        ("job_draft", {"job": "draft"}),
        ("local_review_no_sha", {"local_review": {"sha": "abc"}}),
        ("local_review_own_sha", {"local_review": {"sha": "xyz"}, "sha": "xyz"}),
    ],
)
def test_disqualify_cases(case: str, over: dict[str, object]) -> None:
    """A task that one of these cases rules out is no candidate."""
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''    a = task("a", **over)
    assert lr.candidates([a], {}) == []
'''
new = '''    a = task("a", **over)
    assert lr.candidates([a], {}) == [], case
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''import local_review as lr
'''
new = '''import local_review as lr
import pytest
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
`python -m pytest -q tests/aiplatform/test_lr1_candidates.py -k disqualify_cases` must say `10 passed`.

## Read only these
- `sed -n 1,30p tests/aiplatform/test_lr1_candidates.py`
- `grep -n 'disqualify' tests/aiplatform/test_lr1_candidates.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
