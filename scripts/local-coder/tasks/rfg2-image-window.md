---
id: rfg2-image-window
kind: feature
risk: R1
priority: 64
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/inference/image_window.py
  - tests/aiplatform/test_rfg2_image_window.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfg2_image_window.py
  - ruff check src/aiplatform/inference/image_window.py tests/aiplatform/test_rfg2_image_window.py
  - ruff format --check src/aiplatform/inference/image_window.py tests/aiplatform/test_rfg2_image_window.py
  - mypy --follow-imports=silent src/aiplatform/inference/image_window.py
  - pydoclint src/aiplatform/inference/image_window.py
---
# Images: when image work must wait

## Goal
Create src/aiplatform/inference/image_window.py: the `stop_reason` that `ImageSession.run` asks before each image, as a pure function of facts the caller measured.
- `MIN_FREE_GB = 50.0`, `FACTS_MAX_AGE_S = 60.0`.
- Frozen dataclass `Facts(measured_at: float, owner_waiting: bool, coding: bool, pressure: str, free_gb: float, end_requested: bool)`. `coding` is True while the queue runs a code task.
- `stop_reason(facts: Facts, now: float) -> str | None`. The first that applies wins, in this order: `end_requested` "Image mode was ended."; facts older than FACTS_MAX_AGE_S, from the future, or with a number that is not finite "The Mac's state isn't known."; `owner_waiting` "The Owner's chat comes first."; `coding` "A coding job is running."; `pressure` other than "normal" or "warning" "Memory is short."; `free_gb` under MIN_FREE_GB "The media drive is nearly full."; else None.
- `reader(measure: Callable[[], Facts], clock: Callable[[], float]) -> Callable[[], str | None]` returns the zero-argument function the session takes. A `measure` that raises `OSError` or `ValueError` gives "The Mac's state isn't known.".

## Tests
Create tests/aiplatform/test_rfg2_image_window.py:
- One case per reason, and None for good facts with "normal" and with "warning".
- When everything applies, the order holds: remove the reasons one at a time.
- Edges: exactly 60 seconds old and exactly 50 GB are fine; NaN, an infinity and a future time are not; the pressures "critical", "" and "Normal" stop.
- `reader` calls `measure` every time, and an OSError gives the unknown reason.
- With a real `ImageSession` over the mock engine (see tests/aiplatform/test_image_jobs.py), coding that starts after the first of three images leaves two queued.

## Read only these
- `sed -n 1,20p src/aiplatform/inference/image_jobs.py`
- `sed -n '/^class ImageSession/,$p' src/aiplatform/inference/image_jobs.py`
- `sed -n 1,60p tests/aiplatform/test_image_jobs.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
