---
id: vp1-video-probe
kind: feature
priority: 35
steps: 50
minutes: 30
data_class: public
allowed_paths:
  - scripts/hardware-acceptance/video_probe.py
  - tests/aiplatform/test_video_probe.py
checks:
  - python -m pytest -q tests/aiplatform/test_video_probe.py
  - ruff check scripts/hardware-acceptance/video_probe.py tests/aiplatform/test_video_probe.py
  - ruff format --check scripts/hardware-acceptance/video_probe.py tests/aiplatform/test_video_probe.py
---
# Video probe: stub ``candidates``, ``run``, and ``qualifies``

## Goal
Write the stubs for ``candidates``, ``run``, and ``qualifies`` in
``scripts/hardware-acceptance/video_probe.py``. ``run`` takes an injected runner so tests
use fakes. Results report ``peak_pressure`` (one of ``"normal"``, ``"warning"``,
``"critical"``) and ``pool_mode_after`` (the pool mode string after the run).
``qualifies`` uses those fields, never a fixed megabyte number, and never infers pool mode
from ``success``. The overnight window (10800 s) is in a named constant.

## Read only these
- `sed -n '1,/^def candidates/p' scripts/hardware-acceptance/video_probe.py` (the stubs to fill).

## Rules
- ``OVERNIGHT_WINDOW_S = 10800`` is the named constant for the overnight window.
- ``run`` accepts ``runner: Callable[[list[str], int], tuple[int, str]]`` as a parameter.
- ``run`` returns a dict with keys: ``success`` (bool), ``wall_time_s`` (float),
  ``peak_memory_mb`` (float), ``peak_pressure`` (str), ``pool_mode_after`` (str).
- ``peak_pressure`` is one of ``"normal"``, ``"warning"``, ``"critical"``.
- ``qualifies`` reads ``peak_pressure`` and ``pool_mode_after`` from the result dict.
- ``qualifies`` never uses a fixed megabyte number.
- ``qualifies`` never infers pool mode from ``success``.
- ``candidates(root: Path)`` takes the folder to scan as an argument; no hard-coded drive.

## Tests to write
Build ``tests/aiplatform/test_video_probe.py`` with these concrete tests:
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
