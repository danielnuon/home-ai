---
id: rfg4-video-probe
kind: feature
risk: R1
priority: 63
steps: 70
minutes: 45
data_class: public
depends_on: [mv1-select-video-probe]
allowed_paths:
  - scripts/hardware-acceptance/video_probe.py
  - tests/aiplatform/test_rfg4_video_probe.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfg4_video_probe.py tests/aiplatform/test_mv0_video_qualification.py tests/aiplatform/test_mv1_select_video_probe.py
  - ruff check scripts/hardware-acceptance/video_probe.py tests/aiplatform/test_rfg4_video_probe.py
  - ruff format --check scripts/hardware-acceptance/video_probe.py tests/aiplatform/test_rfg4_video_probe.py
  - mypy --follow-imports=silent scripts/hardware-acceptance/video_probe.py
  - pydoclint scripts/hardware-acceptance/video_probe.py
---
# Video: measure one offline test clip

## Goal
Extend scripts/hardware-acceptance/video_probe.py with the measuring step that feeds `qualifies` and `choose`. The renderer is injected; this script picks, downloads and loads no model.
- `SAMPLE_EVERY_S = 5.0`.
- `measure(model: str, seconds: int, height: int, render: Callable[[], bool], pressure: Callable[[], str], mode: Callable[[], str], clock: Callable[[], float], every_s: float = SAMPLE_EVERY_S) -> tuple[str, int, int, float, list[str], str, bool]`, the sample tuple `choose` reads. It takes one pressure reading before the start, one every `every_s` in a thread while `render` runs, and one after it. `completed` is True only when `render` returned True. An exception from `render` gives False, but KeyboardInterrupt propagates. A `pressure` reading that raises is kept as "unknown", which `qualifies` refuses. The final mode is read after `render` ended. The thread has always ended when `measure` returns.
- `report(samples: Sequence[tuple[str, int, int, float, Sequence[str], str, bool]]) -> str`: sorted JSON with a final newline: `{"version": 1, "samples": [{"model", "seconds", "height", "wall_s", "worst_pressure", "final_mode", "completed", "qualifies"}], "chosen": {"model", "seconds", "height"} or null}`. `worst_pressure` ranks normal, then warning, then any other reading (keep the first such reading).
Add no command-line entry: the desk step that names the models is separate.

## Tests
Create tests/aiplatform/test_rfg4_video_probe.py:
Import the module as tests/aiplatform/test_mv1_select_video_probe.py does. Use fake functions and `every_s=0.01`.
- A good render: completed True, the elapsed time from the scripted clock, at least two readings, final mode "L".
- render returning False or 1, or raising RuntimeError: completed False. KeyboardInterrupt propagates and no thread is left.
- One "critical" reading in the middle makes `qualifies` False, and the report says "critical". A pressure function that raises gives "unknown".
- The report of a passing 720p and a passing 480p sample chooses 720p; with none passing `chosen` is null; the text is the same for the same samples.

## Read only these
- `cat scripts/hardware-acceptance/video_probe.py`
- `sed -n 1,20p tests/aiplatform/test_mv1_select_video_probe.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
