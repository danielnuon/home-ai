---
id: rp4-local-tier
kind: feature
priority: 35
steps: 40
minutes: 30
data_class: public
allowed_paths:
  - scripts/local-coder/replay.py
  - tests/aiplatform/test_replay_local_tier.py
depends_on:
  - rp3-review-choice
checks:
  - python -m pytest -q tests/aiplatform/test_replay_local_tier.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/replay.py tests/aiplatform/test_replay_local_tier.py
  - ruff format --check scripts/local-coder/replay.py tests/aiplatform/test_replay_local_tier.py
---
# Replay: write `local_tier` body

## Goal
Write the body of `local_tier` in `scripts/local-coder/replay.py` exactly as its docstring says.
Create `tests/aiplatform/test_replay_local_tier.py` with the tests below.

## Read only these
- `sed -n '/^def local_tier(/,/^$/p' scripts/local-coder/replay.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines.
- The tier rule compares like with like: model names against model names, families against
  families.
- Inputs: request kind (a string like "CODE", "REVIEW", "REASON"), request size in tokens
  (an int), the resident model name (a string), and a mapping from family name to specialist
  model name (a dict).
- Output: the model name to use for this request.
- If ``size_tokens`` is at or below :data:`RESIDENT_THRESHOLD` (32768), return the resident
  model.
- Otherwise, look up the specialist for the family matching *kind*. If a specialist exists,
  return it; otherwise return the resident model.

## Tests to write
1. ``size_tokens=16384`` (below threshold) returns the resident model regardless of kind.
2. ``size_tokens=65536`` (above threshold), kind="CODE", specialist has "CODE" ->
   "qwen3.8-27b" returns "qwen3.8-27b".
3. ``size_tokens=65536``, kind="CODE", no specialist for "CODE" returns the resident model.
4. ``size_tokens=32768`` (exactly at threshold) returns the resident model.
5. ``size_tokens=32769`` (one above threshold), kind="REVIEW", specialist has "REVIEW" ->
   "qwen3.6-27b" returns "qwen3.6-27b".
6. Empty specialists dict with above-threshold request returns the resident model.

## Done when
Every command under `checks` passes.
