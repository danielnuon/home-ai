---
id: lr1b-candidate-faults
kind: feature
risk: R1
priority: 2
steps: 60
minutes: 40
data_class: public
depends_on: [lr4d-report-main]
allowed_paths:
  - scripts/local-coder/local_review.py
  - tests/aiplatform/test_lr1_candidates.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr1_candidates.py tests/aiplatform/test_lr2_read_review.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/local_review.py tests/aiplatform/test_lr1_candidates.py
  - ruff format --check scripts/local-coder/local_review.py tests/aiplatform/test_lr1_candidates.py
  - mypy --follow-imports=silent scripts/local-coder/local_review.py
---
# Local reviewer: three faults in choosing what to review

## Goal
In scripts/local-coder/local_review.py the docstrings of `coder_of` and `candidates` are right and the bodies are not. Fix the code, not the docstrings.

1. `_qualifies_review_task`: a task that has the review id but no `reviews` value must block. Now it lets the task through, so one commit could be reviewed twice. New body: when `review_job.review_id(tid)` is not in `id_to_task`, return True; otherwise return whether `reviews` equals `tid`, `state` is not "pending" or "running", the task has a `sha`, and `review_sha` differs from it. The `all_ids` argument is then unused: delete it here, in `_task_qualifies` and in `candidates`.
2. `candidates`: with more than `MAX_OPEN` open reviews `room` is negative, and `qualified[:room]` then returns tasks. Use `room = max(0, MAX_OPEN - open_count)`.
3. `coder_of`: only the newest entry with `ok` true counts. When its `model` is not a non-empty string, return `DEFAULT_CODER`; now an older entry's model is returned, and a number would be turned into text.
4. `_qualifies_basic` repeats the state test of `_qualifies_state`: remove the state lines from `_qualifies_basic` and end it with the branch test.

## Tests
Change only tests/aiplatform/test_lr1_candidates.py. Each new case must fail without its fix.
- `test_candidates_room_one_running` and `test_candidates_room_done_review` use `rv-a`, the review of `a` itself, which hides fault 1. Name that review task "rv-z" with `reviews` "z". In `test_candidates_room_two_running` name them "rv-y" and "rv-z".
- An existing "rv-a" without `reviews`, once "running" and once "done", with `a` having a sha: `[]`.
- An existing "rv-a" in state "running" with `reviews` "a" and another `review_sha` than a's sha: `[]`.
- Tasks a and b with three pending reviews "rv-x", "rv-y", "rv-z": `[]`.
- `coder_of`: an older ok entry with model "old" and a newer ok entry without a model, with "" and with 3: `DEFAULT_CODER` each time.
- Turn the ten `test_disqualify_*` tests into one parametrized test with an id per case. Keep every case.
- Ties: two tasks with the same `updated` come in id order; a newer `updated` comes first.

## Read only these
- `sed -n '/^def _qualifies_basic/,/^def pick_reviewer/p' scripts/local-coder/local_review.py`
- `sed -n '/^def coder_of/,/^def verdict_text/p' scripts/local-coder/local_review.py`
- `cat tests/aiplatform/test_lr1_candidates.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
