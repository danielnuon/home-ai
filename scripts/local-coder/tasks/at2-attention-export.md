---
id: at2-attention-export
kind: feature
risk: R2
priority: 7
steps: 70
minutes: 45
data_class: public
depends_on: [at1-attention-rows]
gates: [done:mh4-case-file, done:wp4-export-items]
allowed_paths:
  - scripts/local-coder/attention.py
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_at2_attention_export.py
checks:
  - python -m pytest -q tests/aiplatform/test_at2_attention_export.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/attention.py scripts/local-coder/task_queue.py tests/aiplatform/test_at2_attention_export.py
  - ruff format --check scripts/local-coder/attention.py scripts/local-coder/task_queue.py tests/aiplatform/test_at2_attention_export.py
  - mypy --follow-imports=silent scripts/local-coder/attention.py scripts/local-coder/task_queue.py
  - pydoclint scripts/local-coder/attention.py scripts/local-coder/task_queue.py
---
# Tell the Owner: into the export

## Goal
1. Write the body of `rows` in scripts/local-coder/attention.py, exactly as its docstring says: one private helper per source, each with its own `except Exception` that gives no rows. Delete its `_ = ...` and `_not_written(...)` lines, then `_not_written` and the NoReturn import: it is the last stub.
2. In `export_view` of scripts/local-coder/task_queue.py add the key `"attention": attention.rows(q.root, datetime.datetime.now(datetime.UTC))` after `"reviews"`, and `import attention` beside the other sibling imports. Nothing else in that file changes.

## Tests
Create tests/aiplatform/test_at2_attention_export.py.
Import the queue as tests/aiplatform/test_local_queue.py does (its first 40 lines). Use tmp_path.
- An empty queue folder: `rows` is [] and `queue.json` has `attention` [].
- A case file from `main_heal.save_case` with step "parked", a closed line with `reverted` true, a `validation.json` that is not ok and one parked item (`work/x1/state.json`): the rows come in the documented order, and `queue.json` holds them.
- Each source broken in turn (broken JSON, a symbolic link, `work_items.view` patched to raise RuntimeError): the other rows are still there and `write_status` still writes `queue.json`.
- A closed file of 100,000 bytes whose last line is good: that line is used, and a cut first line does no harm.
- 30 parked items: 20 rows.
- A marker word in the request text, in a broken line of the closed file and in a failure text of another shape is nowhere in `queue.json`.

## Read only these
- `sed -n '/^def rows(/,$p' scripts/local-coder/attention.py`
- `sed -n '/^def export_view(/,/^def export_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^import /p;/^from /p' scripts/local-coder/task_queue.py`
- `sed -n '/^def read_file(/,/^def write_file(/p' scripts/local-coder/work_items.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
