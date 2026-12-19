---
id: rp3-review-choice
kind: feature
priority: 35
steps: 40
minutes: 30
data_class: public
allowed_paths:
  - scripts/local-coder/replay.py
  - tests/aiplatform/test_replay_review_choice.py
depends_on:
  - rp2-score
checks:
  - python -m pytest -q tests/aiplatform/test_replay_review_choice.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/replay.py tests/aiplatform/test_replay_review_choice.py
  - ruff format --check scripts/local-coder/replay.py tests/aiplatform/test_replay_review_choice.py
---
# Replay: write `review_choice` body

## Goal
Write the body of `review_choice` in `scripts/local-coder/replay.py` exactly as its docstring says.
Create `tests/aiplatform/test_replay_review_choice.py` with the tests below.

## Read only these
- `sed -n '/^def review_choice(/,/^def local_tier(/p' scripts/local-coder/replay.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines.
- The fallback reviewer is the local 27B from ``config/models.plan.json``
  (``Qwen3.6-27B-OptiQ-4bit``), never a 72B model (it doesn't fit beside the resident model).
- Prefer a model whose ``family_of_origin`` differs from the coder's family.
- Return the first such model name from the catalog.
- If no model with a different family exists, return :data:`REVIEW_FALLBACK_MODEL`.

## Tests to write
Build a catalog dict mapping model names to ``{"family_of_origin": ...}``. 1. Coder is
``Family.CODE`` (qwen family); catalog has a qwen model and a mistral model. Returns the
mistral model name. 2. Coder is ``Family.CODE``; catalog has only qwen models. Returns
``"qwen3.6-27B-OptiQ-4bit"``. 3. Coder is ``Family.REASON`` (qwen family); catalog has
qwen and llama models. Returns the llama model name. 4. Empty catalog returns the fallback.
5. The fallback model name is exactly ``"qwen3.6-27B-OptiQ-4bit"``.

## Done when
Every command under `checks` passes.
