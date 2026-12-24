---
id: ms4-host-occupancy
kind: feature
risk: R1
priority: 2
steps: 40
minutes: 30
data_class: public
depends_on: [ms3-host-memory]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_ms4_host_occupancy.py
tests:
  - tests/aiplatform/test_ms4_host_occupancy.py
checks:
  - python -m pytest -q -p no:cacheprovider tests/aiplatform/test_ms4_host_occupancy.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_ms4_host_occupancy.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_ms4_host_occupancy.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Add the Mac's memory pressure and swap to occupancy.jsonl

## Read first
- `sed -n 1543,1550p scripts/local-coder/task_queue.py` (`_log_occupancy`)
- `sed -n 70,82p scripts/local-coder/task_queue.py` (imports; `occupancy` is imported the same way)
- `sed -n 1,40p scripts/local-coder/host_stats.py` (`read_host` returns pressure_level and swap_used_mb)

## Change
`import host_stats` next to `import occupancy`. In `_log_occupancy`, build the line as
`{**occupancy.sample(now(), running, ready), **host_stats.read_host()}` and write it as today.
Keep the OSError handling. Nothing else changes.

## Tests (new file)
Monkeypatch `tq.host_stats.read_host` to return `{"pressure_level": 2, "swap_used_mb": 10.5}` and call
`tq._log_occupancy` with a fake queue whose `root` is tmp_path, running 3 and an empty ready list: the
last line of occupancy.jsonl has running 3, ready 0, pressure_level 2 and swap_used_mb 10.5. With
read_host returning both None, the keys are present with null.
