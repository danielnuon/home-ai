---
id: rfm12-triage-clock
kind: feature
risk: R1
priority: 67
steps: 80
minutes: 50
data_class: public
gates: [done:rfm11-weekly-triage, done:rfm9-scan-summary, done:rfi1-idea-ask, done:ob3-brain-outbox]
allowed_paths:
  - src/aiplatform/pipeline_engine/triage_clock.py
  - src/control_center/wiring.py
  - src/control_center/build.py
  - tests/control_center/test_page_sources.py
  - tests/aiplatform/test_rfm12_triage_clock.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm12_triage_clock.py tests/control_center/test_page_sources.py
  - ruff check src/aiplatform/pipeline_engine/triage_clock.py src/control_center/wiring.py src/control_center/build.py tests/control_center/test_page_sources.py tests/aiplatform/test_rfm12_triage_clock.py
  - ruff format --check src/aiplatform/pipeline_engine/triage_clock.py src/control_center/wiring.py src/control_center/build.py tests/control_center/test_page_sources.py tests/aiplatform/test_rfm12_triage_clock.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/triage_clock.py src/control_center/wiring.py src/control_center/build.py
  - pydoclint src/aiplatform/pipeline_engine/triage_clock.py src/control_center/wiring.py src/control_center/build.py
---
# Maintenance: run the triage every Sunday night

## Goal
Create src/aiplatform/pipeline_engine/triage_clock.py. Brain's engine holds the register and the router, so it runs the triage in one background thread.
- `due(last: str, now: datetime) -> bool`: `now` is America/Los_Angeles time; True on a Sunday from 03:00 up to 05:00 when `now.date().isoformat() != last`.
- `class TriageClock` with `__init__(self, state: Path, run: Callable[[Callable[[], bool]], TriageReport], now: Callable[[], datetime])`, `last_triaged(self) -> dict[str, str]` (the state's `triaged`, `{}` when missing or not a map of text to text), `tick(self) -> bool` and `start(self, every_s: float = 600.0) -> threading.Thread` (a daemon thread that calls `tick` and waits on an Event; `close()` ends it).
- `tick` returns False when not due. Otherwise it writes `{"night": date, "result": "started", "triaged": <as before>}` to `state` first, runs `run(stop)` where `stop` is True from 05:00 local time, and then stores the report's numbers and its `triaged` or the exception's class name as `result`. It never raises, never runs twice at once and logs no finding text. Write the state atomically; a missing or broken one reads as "".
- In src/control_center/wiring.py, only when `engine == "local"` and `live`, start one clock with `state = <the engine data folder> / "triage.json"` and a `run` that calls `run_triage(Findings(<its own connection to tasks.db in that folder>), "home-ai", router_ask(local.router, "Custodian"), Outbox().request, stop, clock.last_triaged(), <today's date>)`. Open the connection as `assemble` does for the register, inside `run`, and close it there. Brain's wiring starts it because the outbox is Brain's and `aiplatform` never imports `control_center`.
- In src/control_center/build.py remove the `/maintenance` area's `to_come` sentence about the weekly triage.

## Tests
Create tests/aiplatform/test_rfm12_triage_clock.py:
- `due`: Sunday 02:59, 03:00, 04:59 and 05:00, a Monday, and the same date again. One case in July, so the zone is used and not a fixed offset.
- `tick` runs once per night; the state is written before `run` is called; a run that raises stores the class name and is not retried that night.
- The report's `triaged` is in the state and comes back from `last_triaged`; a run that raises keeps the old one.
- `stop` turns True at 05:00. A second `tick` from another thread during a run returns False.
- `start` with `every_s=0.01` ticks and `close()` ends the thread within a second.
- `build_mock_backends()` and the live stand-in composition start no thread with the clock's name.

## Read only these
- `sed -n 84,125p src/control_center/wiring.py`
- `grep -n '    def request' -A12 src/control_center/backends/outbox.py`
- `grep -n 'register = sqlite3' -A2 src/aiplatform/pipeline_engine/standin.py`
- `grep -n '^def ' -A4 src/aiplatform/jobs/weekly_triage.py src/aiplatform/jobs/idea_ask.py`
- `grep -n '"/maintenance",' -A7 src/control_center/build.py`
- `sed -n '/^def test_a_partly_built/,/^def test_no_phase/p' tests/control_center/test_page_sources.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
