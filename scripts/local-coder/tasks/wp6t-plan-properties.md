---
id: wp6t-plan-properties
kind: tests
risk: R0
priority: 7
steps: 45
minutes: 35
data_class: public
depends_on: [wp6a-parser-properties]
allowed_paths:
  - tests/aiplatform/test_wp6t_plan_properties.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp6t_plan_properties.py
  - ruff check tests/aiplatform/test_wp6t_plan_properties.py
  - ruff format --check tests/aiplatform/test_wp6t_plan_properties.py
---
# Property tests: the tasks made from a plan

## Goal
scripts/local-coder/work_plan.py and work_items.py turn an accepted plan into queue tasks. Create tests/aiplatform/test_wp6t_plan_properties.py. Hypothesis tests get `@settings(max_examples=100, deadline=None)`. Copy the imports of tests/aiplatform/test_wp6a_parser_properties.py, import only what you use, and add `import task_queue` and `import work_items as wi` beside `import work_plan as wp`.

1. For any text `t`: let `spec = wp.planner_spec("a", "requirements", [("The request", t)])`. In `spec.split("\n## The request\n", 1)[1]`, every line up to the next line that starts with `## ` is empty or starts with four spaces. And `task_queue.parse_front(spec)` equals the front matter for the request "x".
2. For 1 to 4 code slices (`st.integers(1, 4)`; slice `n` is `CODE` with `file` f"src/aiplatform/vault/c{n}.py" and `test_file` f"tests/aiplatform/test_c{n}.py"): `specs = wp.slice_specs("i" * 40, "text", plan(*slices))`. The ids are unique and at most 64 characters. With `front = task_queue.parse_front(spec)`, the first task has no `depends_on` or an empty one, and every other task's `depends_on` is a list of just the id before it.
3. For any tuple of up to 5 states from pending, running, review, done, blocked and cancelled, any `verdict` of "", approve, changes and none, any `ci` of "", fixable and other, and `fixes` 0 to 3: with `wp.Facts(requirements=True, approved=True, plan=True, tasks=..., verdict=..., ci=..., fixes=..., act=False)`, `wp.decide` gives an action in `wp.ACTIONS` that is neither "approve" nor "queue_fix".
4. Exact: `wi.store_answer(tmp_path, "plan", {"version": 1, "slices": ["é"]})` writes `tmp_path / wi.PLAN` whose text is `json.dumps(..., indent=2, ensure_ascii=False)` of the same object plus one newline. `wi.items(tmp_path)` is an empty list when `tmp_path / "work"` is missing, when it is a file, and when it is a link to a real folder that holds a folder "a" (three tests).

## How to work
- Write the file once, run the checks, then fix it with small `python3` replace scripts. Every docstring is one sentence on one line.
- `st.text()` alone is right for "any text". Do not build your own alphabets or filters.
- Do not read more of work_plan.py than is listed. If a test shows a real bug in it, leave the test failing, change no source file, and say so when you submit.

## Read only these
- `cat tests/aiplatform/test_wp6a_parser_properties.py`
- `grep -n '^def slice_specs' -A3 scripts/local-coder/work_plan.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
