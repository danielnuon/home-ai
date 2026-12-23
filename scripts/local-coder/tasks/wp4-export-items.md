---
id: wp4-export-items
kind: feature
risk: R2
priority: 5
steps: 60
minutes: 40
data_class: public
depends_on: [wp3-item-reviews]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp4_export_items.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp4_export_items.py tests/aiplatform/test_local_queue_metrics.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_self_help.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wp4_export_items.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wp4_export_items.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: export the work items for Brain

## Goal
Brain can't read the queue folder. Beside `queue.json`, write `work.json` to the same export folder: what the Owner needs to read and approve a work item.

1. In scripts/local-coder/task_queue.py, give `export_status` a third parameter `name: str = "queue.json"`, used for both the temporary file's name and the final name. Nothing else in it changes.
2. In `Queue.write_status`, inside the existing `try` that exports, after the `queue.json` line: `export_status(self.export_dir, {"version": 1, "updated": now(), "items": work_items.view(self.root)}, "work.json")`.
3. `export_view`: leave tasks that have a `work_step` (planner tasks) out of `tasks`, `counts` and `events`, the way it leaves out review tasks. Never export `work_item` or `work_step`.

## Tests
Create tests/aiplatform/test_wp4_export_items.py. Import the queue as tests/aiplatform/test_local_queue.py does (its first 40 lines) and `from tests.aiplatform.test_work_plan import REQUIREMENTS`. Build a `Queue` with an export folder in `tmp_path` and one item whose `request.md` says "SECRET words".
- Before approval `work.json` has one item with the keys `id`, `state`, `note`, `updated`, `requirements`, `digest`; `digest` is the sha256 of `requirements`; the file's mode is 640.
- "SECRET" is in neither `work.json` nor `queue.json`; no planner task's id is in `queue.json`, and its counts leave it out.
- No items: `items` is an empty list. No export folder: `write_status` still works.
- `work_items.view` raising `RuntimeError`: `queue.json` is written and the queue goes on.

## Read only these
- `sed -n '/    def write_status(/,/^def id_list(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def export_view(/,/^def last_json(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def view/,/^def advance/p' scripts/local-coder/work_items.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no Docker, no git, no model, no new packages, only made-up values.

## Done when
All checks pass.
