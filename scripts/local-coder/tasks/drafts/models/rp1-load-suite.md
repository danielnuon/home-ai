---
id: rp1-load-suite
kind: feature
priority: 35
steps: 40
minutes: 30
data_class: public
allowed_paths:
  - scripts/local-coder/replay.py
  - tests/aiplatform/test_replay_load_suite.py
checks:
  - python -m pytest -q tests/aiplatform/test_replay_load_suite.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/replay.py tests/aiplatform/test_replay_load_suite.py
  - ruff format --check scripts/local-coder/replay.py tests/aiplatform/test_replay_load_suite.py
---
# Replay: write `load_suite` body

## Goal
Write the body of `load_suite` in `scripts/local-coder/replay.py` exactly as its docstring says.
Create `tests/aiplatform/test_replay_load_suite.py` with the tests below.

## Read only these
- `sed -n '/^def load_suite(/,/^def score(/p' scripts/local-coder/replay.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Each ``queue/work/<wi>/`` folder contains a ``log.jsonl`` file. Parse each line as JSON.
- Extract fields: ``id``, ``family``, ``kind``, ``size_tokens``, ``model``, ``verdict``,
  ``review_fixes``, ``minutes``. If a field is missing, use the default: ``verdict`` defaults
  to ``"unknown"``, ``review_fixes`` defaults to ``0``, ``minutes`` defaults to ``0.0``.
- Skip folders that do not contain a ``log.jsonl`` file.
- Sort the result list by ``id`` ascending.

## Tests to write
Build a temporary directory with ``queue/work/`` subfolders. 1. One task with all fields
present returns a list of one dict with those values. 2. A task missing ``review_fixes``
gets ``0``; missing ``minutes`` gets ``0.0``. 3. Two tasks: ids ``a-1`` and ``a-2`` are
sorted ascending. 4. A folder without ``log.jsonl`` is skipped. 5. An empty suite_dir
returns ``[]``. 6. A ``log.jsonl`` line with extra fields keeps only the known keys.

## Done when
Every command under `checks` passes.
