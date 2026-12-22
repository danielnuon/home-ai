---
id: pb4-spec-type
kind: fix
risk: R1
priority: 10
steps: 45
minutes: 30
data_class: public
depends_on: [pb3t-count-errors]
allowed_paths:
  - scripts/local-coder/prompt_budget.py
  - tests/aiplatform/test_prompt_wrong_type.py
checks:
  - python -m pytest -q tests/aiplatform/test_pb1_prompt_budget.py tests/aiplatform/test_prompt_wrong_type.py
  - ruff check scripts/local-coder/prompt_budget.py tests/aiplatform/test_prompt_wrong_type.py
  - ruff format --check scripts/local-coder/prompt_budget.py tests/aiplatform/test_prompt_wrong_type.py
---
# Refuse a spec that is not text before counting tokens

## Goal
`within_budget(42, [], 10, len)` raises AttributeError, and `within_budget(b"x", [], 10, len)` returns True. Both must raise ValueError before `count_tokens` is called. One test is also wrong and must be corrected.

## Read only these
- `sed -n 38,85p scripts/local-coder/prompt_budget.py`
- `cat tests/aiplatform/test_prompt_wrong_type.py`

## Do
1. In `within_budget`, before the blank check, add `if not isinstance(spec, str): raise ValueError("spec must be a string")`.
2. In test_prompt_wrong_type.py, `test_within_budget_negative_count_in_excerpt_not_hidden` ends with `counter.assert_not_called()`. That is wrong: the third count is the invalid one, so the counter is called three times. Replace that line with `assert counter.call_count == 3`. Keep the `counter.assert_not_called()` in the other test.
3. Change nothing else.

## Done when
Every check passes in /work.
