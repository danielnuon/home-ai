---
id: ad3-build-report
kind: feature
risk: R1
priority: 6
steps: 60
minutes: 40
data_class: public
depends_on: [ad2-build-tool]
allowed_paths:
  - src/control_center/backends/build_report.py
  - src/control_center/wiring.py
  - tests/control_center/test_ad3_build_report.py
checks:
  - python -m pytest -q tests/control_center/test_ad3_build_report.py tests/control_center/test_engine_chat.py tests/control_center/test_live_data.py
  - ruff check src/control_center/backends/build_report.py src/control_center/wiring.py tests/control_center/test_ad3_build_report.py
  - ruff format --check src/control_center/backends/build_report.py src/control_center/wiring.py tests/control_center/test_ad3_build_report.py
  - mypy --follow-imports=silent src/control_center/backends/build_report.py src/control_center/wiring.py
  - pydoclint src/control_center/backends/build_report.py src/control_center/wiring.py
---
# Brain: give Atlas the build report

## Goal
1. Create src/control_center/backends/build_report.py with one public function, `build_report(jobs: LocalQueue, requests: Requests, plan: BuildProgress) -> BuildReport` (the protocols are in backends/protocols.py). It calls `jobs.overview()` and `requests.overview()` once each and maps them:
   - `problem` is the queue's `problem` or ""; `updated` its ISO time or ""; `stale`, `workers` and `counts` as they are.
   - A task's `why` is `waiting` for a pending task and `note` for any other; `updated` its ISO time or "". The order is: running, blocked, review, pending, then the rest, and within one state the queue's order.
   - Requests keep their order. When `available` is False there are none.
   - `now` is `f"{plan.focus.title} (plan of {plan.updated})"`; `next_up` is `plan.next`; phases are name, state and note.
2. src/control_center/wiring.py, in `build_mock_backends`: make the `local_queue` backend before the engine, as `jobs`, and use it in `Backends(...)`. Pass `build=` to `StandInOptions` and `LocalOptions`: a function without arguments that returns `build_report(jobs, requests, load_build_progress())`. `requests` there is `FileRequests(EXPORT_PATH.with_name(EXPORT_NAME), Outbox())` when `live`, never the mock, and `MockRequests()` otherwise. Leave the `requests=` field of `Backends(...)` alone.

## Tests
Create tests/control_center/test_ad3_build_report.py:
- One task in each state maps to the right `why`, and the order is as written above.
- A queue with a problem gives that problem and no tasks. Requests that aren't available give none.
- `build_mock_backends(engine="standin")` still builds.
- With `live=True` and no export file the report has a problem and no requests: nothing made up. Call `build_report` with `FileJobs(tmp_path / "queue.json")` and `FileRequests(tmp_path / "work.json", Outbox(tmp_path))`.
- `build_report` writes nothing: tmp_path is empty afterwards.

## Read only these
- `sed -n 1,60p src/control_center/wiring.py`
- `sed -n '/^def build_mock_backends/,$p' src/control_center/wiring.py`
- `sed -n '/^class QueueTask/,/^class QueueEvent/p;/^class LocalQueueOverview/,/^class QueueRunCommand/p' src/control_center/contract/local_queue.py`
- `sed -n '/^class RequestRow/,/^class RequestView/p' src/control_center/contract/requests.py`
- `cat src/control_center/contract/build_progress.py`
- `sed -n '/^class BuildTask/,/^def _not/p' src/aiplatform/pipeline_engine/build_view.py`
- `grep -n 'class LocalQueue\|class Requests' -A12 src/control_center/backends/protocols.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
