---
id: mf1-mflux-engine
kind: feature
priority: 35
steps: 50
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/inference/mflux_engine.py
  - tests/aiplatform/test_mflux_engine.py
checks:
  - python -m pytest -q tests/aiplatform/test_mflux_engine.py
  - ruff check src/aiplatform/inference/mflux_engine.py tests/aiplatform/test_mflux_engine.py
  - ruff format --check src/aiplatform/inference/mflux_engine.py tests/aiplatform/test_mflux_engine.py
---
# Mflux engine: stub the ``MfluxEngine`` class

## Goal
Write the stub for ``MfluxEngine`` in ``src/aiplatform/inference/mflux_engine.py``. The class
must implement the ``ImageEngine`` protocol from ``image_jobs.py``:
``generate(self, request: ImageRequest, out_path: Path) -> None``. Its ``__init__`` takes
an injected runner and a ``weights_dir: Path``. Out-of-range size or steps raise
``ValueError`` before the runner is called; a missing weights folder raises ``RuntimeError``
naming the folder.

## Read only these
- `sed -n '1,/^class MfluxEngine/p' src/aiplatform/inference/mflux_engine.py` (the stub to fill).
- `sed -n '/^class ImageEngine/,/^class MockImageEngine/p' src/aiplatform/inference/image_jobs.py` (the protocol).

## Rules
- ``__init__`` validates ``weights_dir`` exists; raises ``RuntimeError(f"weights folder not found: {weights_dir}")`` otherwise.
- ``generate`` validates ``request.width`` and ``request.height`` are in ``FLUX_SIDES``; raises
  ``ValueError`` with the side value if not. Validates ``request.steps`` is in
  ``FLUX_STEPS_MIN`` to ``FLUX_STEPS_MAX``; raises ``ValueError`` if not.
- Validation happens **before** any call to ``self._runner``.
- The runner is stored as ``self._runner`` and called as ``self._runner(argv, timeout)``.
- No free function with its own argument list; everything is on the class.
- Keep the module docstring and constants as they are.

## Tests to write
Build ``tests/aiplatform/test_mflux_engine.py`` with these concrete tests:
1. ``__init__`` with a real ``weights_dir`` that exists: no exception.
2. ``__init__`` with a non-existent ``weights_dir``: raises ``RuntimeError`` naming the folder.
3. ``generate`` with valid size (1024, 1024) and steps (4): calls runner once with correct argv.
4. ``generate`` with width 512, height 512, steps 1: calls runner with minimal params.
5. ``generate`` with width 256 (not in ``FLUX_SIDES``): raises ``ValueError`` before runner call.
6. ``generate`` with steps 0 (below ``FLUX_STEPS_MIN``): raises ``ValueError`` before runner call.
7. ``generate`` with steps 9 (above ``FLUX_STEPS_MAX``): raises ``ValueError`` before runner call.
8. Runner returns exit code 1: ``generate`` raises ``RuntimeError``.
9. Runner returns exit code 0: ``generate`` completes without raising.
10. Property test with Hypothesis: for any valid ``ImageRequest`` (width, height in ``FLUX_SIDES``,
    steps in range), ``generate`` calls the runner exactly once. ``max_examples`` at most 200.
