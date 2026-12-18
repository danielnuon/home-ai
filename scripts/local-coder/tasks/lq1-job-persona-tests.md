---
id: lq1-job-persona-tests
kind: test
priority: 42
steps: 60
minutes: 30
data_class: public
allowed_paths:
  - tests/control_center/test_local_queue_job_kind.py
checks:
  - python -m pytest -q tests/control_center/test_local_queue_job_kind.py
  - ruff check tests/control_center/test_local_queue_job_kind.py
  - ruff format --check tests/control_center/test_local_queue_job_kind.py
---
# Jobs page backend: tests for the job kind and persona of each task

## Goal
`parse_export` in `src/control_center/backends/local_queue.py` now reads `job` and `persona`
for each task. Create the NEW file `tests/control_center/test_local_queue_job_kind.py` with
about 6 tests. Change no other file.

## Read only these
- `grep -n "def _job\|def _persona\|^JobKind\|^PERSONA_ID" -A4 src/control_center/backends/local_queue.py`
- `grep -n "^def export\|^NOW" -A30 tests/control_center/test_local_queue.py`. This is the
  helper that builds a valid export dict. Import it with
  `from tests.control_center.test_local_queue import NOW, export`.
- `grep -n "def parse_export" -A3 src/control_center/backends/local_queue.py`

## How to build a case
```python
data = export()
data["tasks"][0]["job"] = "draft"
data["tasks"][0]["persona"] = "arc-1-blueprint"
task = parse_export(data, NOW).tasks[0]
```
(If `data["tasks"]` is keyed differently, follow what `export()` returns.)

## Tests to write
1. `job` "draft", "triage" and "summarize" come through unchanged.
2. A task with no `job` key reads as "code".
3. An unknown job ("deploy"), a non-string (`3`) and `None` each read as "code".
4. A valid persona id comes through unchanged.
5. A persona with capitals, a space, a slash or `"../x"`, and a 65-character id, each read as
   `None`.
6. A task with no `persona` key reads as `None`.
Give every test a one-line docstring and `-> None`. Run `ruff format` on the file at the end.
