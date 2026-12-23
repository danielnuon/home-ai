---
id: lr3-compare
kind: feature
risk: R1
priority: 6
steps: 60
minutes: 40
data_class: public
depends_on: [lr2-read-review]
allowed_paths:
  - scripts/local-coder/local_review.py
  - tests/aiplatform/test_lr3_compare.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr3_compare.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/local_review.py tests/aiplatform/test_lr3_compare.py
  - ruff format --check scripts/local-coder/local_review.py tests/aiplatform/test_lr3_compare.py
  - mypy --follow-imports=silent scripts/local-coder/local_review.py
---
# Local reviewer: compare its verdicts with the frontier ones

## Goal
In scripts/local-coder/local_review.py, write the bodies of `frontier_records`, `compare` and `rates`. Each body is now `_ = ...` plus `_not_written(...)`: replace both lines, keep the docstring, which is the contract. Leave the stubs of other tasks alone.

- `frontier_records`: split with `text.split("\n")` and number lines from 1. Catch `(ValueError, RecursionError)` from `json.loads`. The problem texts are exactly `line <n>: not JSON`, `not an object`, `unknown key`, then `bad id`, `bad verdict`, `bad sha`, `bad confirmed`, `bad reviewer`, `bad time`, `bad defect` (the first that applies, in that order). Use `re.fullmatch`, never `re.match` with `$`.
- Ruff allows at most 6 `return` statements in a function. For the field checks, build a dict of field name to "is it valid" and return the first failing name. In `compare`, pick from `("extra_catch", "false_alarm")` or `("catch", "wrong_reason")` by `confirmed`.
- `compare` needs `import verdict` (a sibling) for `verdict.VERDICTS`, which is `("approve", "changes")`.
- `rates` accepts any iterable, also a generator: make a list first.

## Tests
Create tests/aiplatform/test_lr3_compare.py. Import the module like this at the top of the test file:
```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr  # noqa: E402
```
- `frontier_records`: two valid lines for one id keep the last; a bad line after a good one for the same id leaves the good one; blank lines are skipped but counted in line numbers.
- One parametrized test with a bad line and its exact problem text for every text above, including `confirmed: 1`, `confirmed: "true"`, a 39-character sha, an uppercase sha, an id with a trailing newline, an id of 65 characters, an unknown key, and `[1]`.
- A problem text never contains the line's content (use a defect text such as "made-up-secret").
- `compare`: one parametrized test with at least one row per value in `OUTCOMES`, plus: a different `sha` wins over an unreadable verdict; a missing `sha` on either side is not `other_commit`; a "changes" verdict whose `blocks` is False counts as not blocking; `confirmed` False with `fix` gives `wrong_reason`.
- `rates`: one of each outcome gives `{"caught": (1, 3), "false_alarms": (1, 3)}`; an empty input gives `(0, 0)` twice; a generator works.

## Read only these
- `sed -n '/^FRONTIER_FILE/,/^def pick_reviewer/p' scripts/local-coder/local_review.py`
- `sed -n '/^def frontier_records/,/^def report/p' scripts/local-coder/local_review.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
