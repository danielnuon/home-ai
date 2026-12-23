---
id: wp6t-plan-properties
kind: tests
risk: R0
priority: 7
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - tests/aiplatform/test_wp6t_plan_properties.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp6t_plan_properties.py tests/aiplatform/test_work_plan.py tests/aiplatform/test_work_items.py
  - ruff check tests/aiplatform/test_wp6t_plan_properties.py
  - ruff format --check tests/aiplatform/test_wp6t_plan_properties.py
---
# Property tests for what the planner may write

## Goal
scripts/local-coder/work_plan.py and scripts/local-coder/work_items.py turn a model's answer into queue tasks. Their tests check fixed cases. Create tests/aiplatform/test_wp6t_plan_properties.py with Hypothesis tests (`@settings(max_examples=100, deadline=None)`) and a few exact ones. Import as tests/aiplatform/test_work_plan.py does, and take `CODE`, `DOCS`, `REQUIREMENTS`, `patch` and `plan` from it. Change no other file. If a test shows a real bug, leave the test in, mark nothing as expected to fail, and say so when you submit.

1. For any text `t`: `wp.read_object(t, ("version",))` returns a dict or raises `ValueError`, nothing else. The same for `wp.parse_requirements(t, lambda _: True)` and `wp.parse_plan(t, [], lambda _: True)`.
2. For any JSON value (`st.recursive` over None, booleans, integers, text) put in place of any one key of `REQUIREMENTS` or of `CODE`: the parser returns or raises `ValueError`, nothing else.
3. For any list of texts: when `wp.lines(value, "x", 0, 20)` returns, every line is printable, not empty, at most 300 characters, and starts with none of `#`, `---` and three backticks.
4. For any text as the request: every line of `wp.planner_spec("a", "requirements", [("The request", t)])` after the line `## The request` is empty or starts with four spaces, and `task_queue.parse_front` gives the same front matter as for the request "x".
5. For any text as path: when `wp.check_path(p, "code")` returns, `p` starts with "src/", ends with ".py" and has no "..", no space and no line break.
6. For 1 to 4 slices drawn from `CODE` (each with its own `file` and `test_file` names) and `DOCS`: the ids of `wp.slice_specs` are unique and at most 64 characters for a 40-character item id, every task but the first depends on exactly the one before it, no task may change both a source and a test file, and no `t` task's spec contains a line of `steps`.
7. For any tuple of states from pending, running, review, done, blocked, cancelled, any `verdict`, any `fixes` from 0 to 3 and `act` False: `wp.decide` never returns "approve" or "queue_fix". With any facts, the action is in `wp.ACTIONS`.
8. Exact: `wi.store_answer` writes JSON with two-space indent, keeps "é" as it is and ends with one newline; `wi.items` gives an empty list when `work` is missing, is a file, or is a link to a folder.

## Read only these
- `sed -n 1,95p tests/aiplatform/test_work_plan.py`
- `grep -n "^def \|^class \|^[A-Z_]* =" scripts/local-coder/work_plan.py scripts/local-coder/work_items.py`
- `sed -n '/^def decide/,/^    """$/p' scripts/local-coder/work_plan.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no Docker, no git, no model, no new packages, only made-up values.

## Done when
All checks pass.
