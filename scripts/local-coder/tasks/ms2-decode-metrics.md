---
id: ms2-decode-metrics
kind: feature
risk: R1
priority: 2
steps: 50
minutes: 35
data_class: public
depends_on: [ms1b-decode-usage]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_ms2_decode_metrics.py
tests:
  - tests/aiplatform/test_ms2_decode_metrics.py
checks:
  - python -m pytest -q -p no:cacheprovider tests/aiplatform/test_ms2_decode_metrics.py tests/aiplatform/test_queue_attempt_usage.py tests/aiplatform/test_queue_invalid_usage.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_ms2_decode_metrics.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_ms2_decode_metrics.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Write decode time and batch size into metrics.jsonl

## Read first
- `sed -n 520,557p scripts/local-coder/task_queue.py` (`_usage_fields`)
- `sed -n 1,45p tests/aiplatform/test_queue_attempt_usage.py` (how a test drives `_write_metrics`)

## Change
In `_usage_fields`, add `"prefill_ms": _int_or_none("prefill_ms")`,
`"decode_ms": _int_or_none("decode_ms")` and `"max_streams": _int_or_none("max_streams")` to the
returned dict, and mention them in its docstring. Nothing else changes.

## Tests (new file tests/aiplatform/test_ms2_decode_metrics.py)
Following test_queue_attempt_usage.py: an outcome whose usage has prefill_ms 120, decode_ms 1000,
max_streams 4 writes those three values to the metrics line; a usage without them writes None
for all three; negative, float, bool and string values write None.
