---
id: rp2-score
kind: feature
priority: 35
steps: 40
minutes: 30
data_class: public
allowed_paths:
  - scripts/local-coder/replay.py
  - tests/aiplatform/test_replay_score.py
depends_on:
  - rp1-load-suite
checks:
  - python -m pytest -q tests/aiplatform/test_replay_score.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/replay.py tests/aiplatform/test_replay_score.py
  - ruff format --check scripts/local-coder/replay.py tests/aiplatform/test_replay_score.py
---
# Replay: write `score` body

## Goal
Write the body of `score` in `scripts/local-coder/replay.py` exactly as its docstring says.
Create `tests/aiplatform/test_replay_score.py` with the tests below.

## Read only these
- `sed -n '/^def score(/,/^def review_choice(/p' scripts/local-coder/replay.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines.
- "Accepted" means the task reached review and was merged without a review fix:
  ``verdict == "approved"`` and ``review_fixes == 0``.
- "Review fixes" means the task required at least one review fix: ``review_fixes > 0``.
- ``accepted`` is the share (count / total) of accepted tasks.
- ``review_fixes`` is the share (count / total) of tasks with review fixes.
- ``minutes`` is the sum of all ``minutes`` values.
- If the input list is empty, return ``{"accepted": 0.0, "review_fixes": 0.0, "minutes": 0.0}``.

## Tests to write
1. A list of one task with ``verdict="approved"``, ``review_fixes=0`` gives
   ``{"accepted": 1.0, "review_fixes": 0.0, "minutes": 5.0}`` (with ``minutes=5.0``).
2. A list of 10 tasks: 7 accepted, 2 with review fixes, 1 unknown gives
   ``{"accepted": 0.7, "review_fixes": 0.2, "minutes": 50.0}``.
3. An empty list returns ``{"accepted": 0.0, "review_fixes": 0.0, "minutes": 0.0}``.
4. A task with ``verdict="approved"``, ``review_fixes=1`` counts as review_fixes, not accepted.
5. A task with ``verdict="changes"``, ``review_fixes=0`` counts as neither accepted nor review_fixes.
6. Property: for any non-empty list, ``accepted + review_fixes + other == 1.0`` where
   ``other`` is the share of tasks that are neither accepted nor review_fixes.

## Done when
Every command under `checks` passes.
