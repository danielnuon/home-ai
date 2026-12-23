---
id: wp2a-add-work
kind: feature
risk: R2
priority: 3
steps: 70
minutes: 50
data_class: public
depends_on: [wp1-plan-attempt]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp2a_add_work.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp2a_add_work.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_local_queue_self_help.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wp2a_add_work.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wp2a_add_work.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: add a work item's task and read the merge record

## Goal
In scripts/local-coder/task_queue.py, add the small parts that a later task uses to move work items forward. This file is protected: an independent reviewer reads every line.

1. `LEDGER = "ledger.json"` (docstring: the integrator's record of its merges, in the queue folder).
2. `Queue.add_work(self, item: str, task_id: str, spec: str) -> None`: return when `self._maybe_load(task_id)` is not None. Write the spec to `tasks/<task_id>.md`; build the record with `new_task(task_id, front, None)` from `parse_front(spec)`; set `title` from the first `# ` line as `ingest` does and `work_item=item`; for `job` "plan" also `work_step`: "requirements" when the id ends in "-req", else "plan". Run `spec_check.problems(spec, lambda _path: True)`; when it finds any, set `state="blocked"` and the note as `ingest` does, and save with the event `spec_refused`; otherwise save with `queued`.
3. `merged_ids(root: Path) -> list[str]`: the `item` of every entry in `merges` of `LEDGER` whose `reverted` is False. A missing file, bad JSON or any other shape gives an empty list. Never raises.
4. When a new branch replaces an approved one, the approval must go: in `Queue.finish`, where a successful code attempt stores the new `sha`, also `task.pop("review", None)`. In `apply_controls`, `retry` pops it too.

## Tests
Create tests/aiplatform/test_wp2a_add_work.py. Import the queue as tests/aiplatform/test_local_queue.py does (its first 40 lines). Use a real `Queue` in `tmp_path`. Take a planner spec from `work_plan`'s template functions, or write one like the specs in test_local_queue.py.
- `add_work("idea-1", "idea-1-req", spec)`: a pending task with `work_item` "idea-1", `work_step` "requirements", the title and the spec's `data_class`; its file is in `tasks/`. With the id "idea-1-plan" the step is "plan". A second call with the same id changes nothing, also when the task is `done`.
- A code spec gets no `work_step`.
- A spec that `spec_check.problems` refuses (monkeypatch it to return one): `blocked` with the event `spec_refused`.
- `merged_ids`: two merges, one of them reverted, gives one id. Parametrized, each gives []: a missing file, a folder of that name, "[]", "null", not JSON, `{"merges": 5}`, an entry that is no object, an entry without `reverted`.
- A new successful attempt of a task with `review` "approve" has no `review`, and neither has one after `retry`.

## Read only these
- `sed -n '/    def ingest(/,/    def supersede(/p' scripts/local-coder/task_queue.py`
- `sed -n '/    def finish(/,/    def write_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def new_task(/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
