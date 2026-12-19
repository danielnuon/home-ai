---
id: vp2-video-tests
kind: feature
priority: 35
steps: 50
minutes: 30
data_class: public
allowed_paths:
  - tests/aiplatform/test_video_probe.py
checks:
  - python -m pytest -q tests/aiplatform/test_video_probe.py
  - ruff check tests/aiplatform/test_video_probe.py
  - ruff format --check tests/aiplatform/test_video_probe.py
depends_on:
  - vp1-video-probe
---
# Video probe: write the test file

## Goal
Write ``tests/aiplatform/test_video_probe.py`` with concrete tests for the ``candidates``,
``run``, and ``qualifies`` functions. The tests use a fake runner and validate all edge
cases.

## Read only these
- `sed -n '1,/^def candidates/p' scripts/hardware-acceptance/video_probe.py` (the functions to test).

## Rules
- Import the module under test using ``importlib.util`` (same pattern as ``test_factory_mutate_lines.py``).
- The fake runner is a simple ``lambda argv, timeout: (0, "ok")`` or similar.
- All tests are concrete: exact inputs and expected outputs.
- No network, no new dependencies beyond what ``pyproject.toml`` has.

## Tests to write
1. ``candidates`` with a folder containing 3 encoder files returns 3 names.
2. ``candidates`` with an empty folder returns ``[]``.
3. ``run`` with a fake runner returning ``(0, "ok")``: ``success`` is True, ``wall_time_s`` > 0.
4. ``run`` with a fake runner returning ``(1, "fail")``: ``success`` is False.
5. ``run`` result dict contains ``peak_pressure`` and ``pool_mode_after`` keys.
6. ``qualifies`` with ``peak_pressure="normal"`` and ``pool_mode_after="L"``: returns True.
7. ``qualifies`` with ``peak_pressure="critical"``: returns False.
8. ``qualifies`` with ``pool_mode_after="I"``: returns False (must be mode L).
9. ``qualifies`` with ``success=True`` but ``peak_pressure="warning"``: returns False.
10. ``OVERNIGHT_WINDOW_S == 10800``.
