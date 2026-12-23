---
id: yq1-unquote-doubled
kind: fix
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_yq1_unquote_doubled.py
checks:
  - python -m pytest -q tests/aiplatform/test_yq1_unquote_doubled.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_job_metadata_edges.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_yq1_unquote_doubled.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_yq1_unquote_doubled.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: read a doubled quote in a single-quoted value as YAML does

## Goal
The queue reads front matter with its own small parser, and `run.py` reads the same text with PyYAML. In YAML, `''` inside a single-quoted value means one `'`. `unquote` in scripts/local-coder/task_queue.py keeps both, so the two would run different checks. Change `unquote` only: when it removes a pair of single quotes, also replace every `''` in what is left with `'`. A double-quoted value and an unquoted one stay as they are now. Say so in its docstring in one sentence.

There is no git in this sandbox. Edit existing files in place with small replacements; never rewrite a file you have only partly read.

## Tests
Create tests/aiplatform/test_yq1_unquote_doubled.py. Import the queue as tests/aiplatform/test_job_metadata_edges.py does. Do not import yaml: the sandbox has none.
- `unquote("'it''s'")` is `it's`; `unquote("'a'''")` is `a'`; `unquote("''")` is the empty string.
- `unquote('"it\'\'s"')` keeps both quotes: `it''s`. `unquote("it''s")` is unchanged.
- `parse_front` of a spec whose `checks:` block has the item `  - 'grep -q ''a: b'' x.py'` gives `["grep -q 'a: b' x.py"]`.

## Read only these
- `sed -n '/^def unquote/,/^def pid_alive/p' scripts/local-coder/task_queue.py`
- `sed -n 1,40p tests/aiplatform/test_job_metadata_edges.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. No network, no new packages, only made-up values.

## Done when
All checks pass.
