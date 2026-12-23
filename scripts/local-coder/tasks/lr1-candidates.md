---
id: lr1-candidates
kind: feature
risk: R2
priority: 6
steps: 60
minutes: 40
data_class: public
allowed_paths:
  - scripts/local-coder/local_review.py
  - tests/aiplatform/test_lr1_candidates.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr1_candidates.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/local_review.py tests/aiplatform/test_lr1_candidates.py
  - ruff format --check scripts/local-coder/local_review.py tests/aiplatform/test_lr1_candidates.py
  - mypy --follow-imports=silent scripts/local-coder/local_review.py
---
# Local reviewer: which tasks to review

## Goal
In scripts/local-coder/local_review.py, write the bodies of `pick_reviewer`, `coder_of` and `candidates`. Each body is now `_ = ...` plus `_not_written(...)`: replace both lines, keep the docstring, which is the contract. Leave the stubs of other tasks alone.

- `candidates` needs `import review_job` (a sibling module, plain import) for `review_job.review_id(task_id)`, which returns `"rv-" + task_id`, cut to 64 characters.
- Sort with three stable sorts: by id, then by `str(task.get("updated") or "")` descending (`reverse=True` keeps ties in order), then by group.
- `tasks` and `frontier` are never changed.
- Put the qualification test in a private helper if ruff's complexity or return limit complains.

## Tests
Create tests/aiplatform/test_lr1_candidates.py. Import the module like this at the top of the test file:
```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr  # noqa: E402
```
Build tasks with a helper `task(id, **over)` whose defaults are `job="code"`, `data_class="public"`, `branch="local/"+id`, `state="review"`, `updated="1"`.
- `pick_reviewer`: the 27B name loaded gives `"qwen3.6-27b"`; other names loaded give None; the coder being the 27B's own repository gives None.
- `coder_of`: newest entry with `ok` true wins over an older one and over a newer failed one; no history gives `DEFAULT_CODER`; an ok entry with a missing or empty `model` gives `DEFAULT_CODER`.
- Order: tasks a (updated 9, not in frontier), b (frontier `fix`) and c (`done`, frontier `as_is`) give `["b", "c"]`; with an empty frontier, a and b in `review` give `["a", "b"]`.
- Room: one `running` review task leaves room for one; two leave `[]`; a `done` review task takes no room.
- Parametrized, each gives `[]`: `data_class` "internal", `data_class` None, `was_private` True, `branch` None, `state` "blocked", `state` "done" without a frontier record, `state` "cancelled" without one, `job` "draft", a `local_review` when the task has no `sha`, a `local_review` with the task's own `sha`.
- With a frontier record, `state` "done", "cancelled" and "superseded" each qualify, and "blocked" does not.
- `job` None still qualifies; a `local_review` for another `sha` qualifies.
- An existing `rv-a` task with `state` "cancelled", `reviews` "a", `review_sha` X: `a` with sha X gives `[]`, `a` without a sha gives `[]`, `a` with sha Y gives `["a"]`; the same with `reviews` "z", or with state "pending", gives `[]`.

## Read only these
- `sed -n '/^REVIEWERS/,/^def verdict_text/p' scripts/local-coder/local_review.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
