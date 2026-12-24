---
id: ms6t-occupancy-keys
kind: tests
risk: R0
priority: 1
steps: 30
minutes: 20
data_class: public
depends_on: [ms5-host-read-safe]
allowed_paths:
  - tests/aiplatform/test_queue_occupancy_log.py
checks:
  - python -m pytest -q tests/aiplatform/test_queue_occupancy_log.py tests/aiplatform/test_ms4_host_occupancy.py
  - ruff check tests/aiplatform/test_queue_occupancy_log.py
  - ruff format --check tests/aiplatform/test_queue_occupancy_log.py
  - python -c "import pathlib as p; s=p.Path('tests/aiplatform/test_queue_occupancy_log.py').read_text(); [s.index(n) for n in ('pressure_level','swap_used_mb','read_host','monkeypatch')]"
---
# Occupancy test: expect the two memory values

## Why
Each line of occupancy.jsonl now also holds `pressure_level` and `swap_used_mb` (task ms4). `test_pre_dispatch_occupancy_snapshot` in tests/aiplatform/test_queue_occupancy_log.py still expects exactly the four old keys, so it fails. The two new keys are wanted: change the test, not the queue.

## Do
In `test_pre_dispatch_occupancy_snapshot` only:
1. Add the parameter `monkeypatch: pytest.MonkeyPatch` after `tmp_path: Path`, and `import pytest` in its own group below the standard imports.
2. As the first statement of the test, replace the reader, so the test never runs a real command:
```python
    memory = {"pressure_level": 2, "swap_used_mb": 10.5}
    monkeypatch.setattr(tq.host_stats, "read_host", lambda: memory)
```
3. Replace the assertion on the key set with these three lines:
```python
    assert set(record.keys()) == {"time", "running", "ready", "eligible", *memory}
    assert record["pressure_level"] == 2
    assert record["swap_used_mb"] == 10.5
```
Keep every other assertion as it is.

## Read only these
- `cat tests/aiplatform/test_queue_occupancy_log.py`

## Boundaries
Edit in place. Only the listed path. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages.

## Done when
All checks pass.
