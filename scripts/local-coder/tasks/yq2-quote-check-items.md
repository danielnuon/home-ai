---
id: yq2-quote-check-items
kind: fix
risk: R1
priority: 1
steps: 40
minutes: 30
data_class: public
depends_on: [yq1-unquote-doubled]
allowed_paths:
  - scripts/local-coder/work_plan.py
  - tests/aiplatform/test_yq2_quote_check_items.py
checks:
  - python -m pytest -q tests/aiplatform/test_yq2_quote_check_items.py tests/aiplatform/test_work_plan.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/work_plan.py tests/aiplatform/test_yq2_quote_check_items.py
  - ruff format --check scripts/local-coder/work_plan.py tests/aiplatform/test_yq2_quote_check_items.py
  - mypy --follow-imports=silent scripts/local-coder/work_plan.py
  - pydoclint scripts/local-coder/work_plan.py
---
# Task specs: quote every list item that YAML would misread

## Goal
`task_spec` in scripts/local-coder/work_plan.py writes a task's front matter. A check such as `! grep -q old x.py` is written without quotes, and PyYAML reads a leading `!` as a tag and drops it, so the coding agent runs the opposite check. The docstring of `task_spec` already says the right rule. Make the code follow it: add a private helper `_list_item(value: str) -> str` right before `task_spec` and use it for each list item. It returns the value in single quotes, with each `'` inside doubled, when the value is empty, contains `": "` or `" #"`, ends with `":"`, or its first character is in `YAML_FIRST`; otherwise the value as it is. Change nothing else, and no other docstring or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that test.

There is no git in this sandbox. Edit existing files in place with small replacements; never rewrite a file you have only partly read.

## Tests
Create tests/aiplatform/test_yq2_quote_check_items.py. Import `work_plan` and `task_queue` as tests/aiplatform/test_work_plan.py does. Do not import yaml: the sandbox has none.
- The exact line written for each item (parametrize; build a spec with `wp.task_spec({"id": "a1", "checks": [item]}, "T", [("Goal", "g")])`):
  - `! grep -q old x.py` gives `  - '! grep -q old x.py'`
  - `python -c "d['a: b']"` gives `  - 'python -c "d[''a: b'']"'`
  - `echo x #1` gives `  - 'echo x #1'`
  - `echo x:` gives `  - 'echo x:'`
  - `"a" x` gives `  - '"a" x'`
  - the empty string gives `  - ''`
  - `ruff check x.py` and `grep -q a!b x.py` are written as they are.
- For every item above, and for one item per character of `wp.YAML_FIRST` (the character followed by `x y`), `task_queue.parse_front(spec)["checks"]` equals `[item]`, and the written line starts with `  - '` for the ones that need quotes.

## Read only these
- `sed -n '/^YAML_FIRST/,/^BOUNDARIES/p' scripts/local-coder/work_plan.py`
- `sed -n 1,16p tests/aiplatform/test_work_plan.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
