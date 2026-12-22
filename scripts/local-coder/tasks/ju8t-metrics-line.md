---
id: ju8t-metrics-line
kind: tests
risk: R0
priority: 12
steps: 30
minutes: 25
data_class: public
depends_on: [ju7t-null-counts]
allowed_paths:
  - tests/aiplatform/test_queue_invalid_usage.py
checks:
  - python -m pytest --collect-only -q tests/aiplatform/test_queue_invalid_usage.py
  - '! grep -n "lines\[0\]" tests/aiplatform/test_queue_invalid_usage.py'
  - 'python -m pytest -q --tb=short tests/aiplatform/test_queue_invalid_usage.py > /tmp/out.txt 2>&1; grep -q AssertionError /tmp/out.txt && ! grep -q KeyError /tmp/out.txt'
  - ruff check tests/aiplatform/test_queue_invalid_usage.py
  - ruff format --check tests/aiplatform/test_queue_invalid_usage.py
---
# Read the one metrics record correctly

## Goal
In tests/aiplatform/test_queue_invalid_usage.py, every test runs `lines = json.loads((q.root / "metrics.jsonl").read_text())` and then `m = lines[0]`. The file holds one JSON object per line. Here there is exactly one, so `json.loads` returns a dict, and `lines[0]` raises `KeyError: 0` before any real assertion runs. Replace each such pair with `m = json.loads((q.root / "metrics.jsonl").read_text())`. Change nothing else.

The implementation is not on this branch, so the tests should now fail with AssertionError (a missing field), not KeyError. That is the expected result.

## Read only these
- `cat tests/aiplatform/test_queue_invalid_usage.py`

## Done when
Every check above passes in /work. Then submit.
