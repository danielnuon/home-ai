---
id: ms5-host-read-safe
kind: fix
risk: R1
priority: 1
steps: 40
minutes: 30
data_class: public
depends_on: [ms4-host-occupancy]
allowed_paths:
  - scripts/local-coder/host_stats.py
  - tests/aiplatform/test_ms5_host_read_safe.py
checks:
  - python -m pytest -q tests/aiplatform/test_ms5_host_read_safe.py tests/aiplatform/test_ms3_host_memory.py tests/aiplatform/test_ms4_host_occupancy.py
  - ruff check scripts/local-coder/host_stats.py tests/aiplatform/test_ms5_host_read_safe.py
  - ruff format --check scripts/local-coder/host_stats.py tests/aiplatform/test_ms5_host_read_safe.py
  - mypy --follow-imports=silent scripts/local-coder/host_stats.py
  - pydoclint scripts/local-coder/host_stats.py
---
# Host memory: odd output must never stop the queue

## Why
`read_host` in scripts/local-coder/host_stats.py says it never raises, and the queue's main loop calls it once a minute and catches only OSError. But `parse_swap_used_mb` raises on "used = " (IndexError) and on "used = 1234,50M" (ValueError), which would stop the whole queue.

## Do
1. Add `import re` and, below the imports, `_SWAP_USED = re.compile(r"\bused = (\d+(?:\.\d+)?)([MG])(?!\w)", re.ASCII)`.
2. In `parse_swap_used_mb` replace the code below the docstring with: search `_SWAP_USED` in the text; return None when there is no match; otherwise `float` of the first group, times 1024 when the second group is "G". Say in the Returns section that a value in any other form gives None.
3. In `read_host` make both `except` lines `except (OSError, ValueError, subprocess.TimeoutExpired):`; undecodable output raises a ValueError. Add ValueError to the sentence about it in the docstring.

## Tests
Create tests/aiplatform/test_ms5_host_read_safe.py. Load the module as tests/aiplatform/test_ms3_host_memory.py does.
- `parse_swap_used_mb` gives None for "used = ", "used = 1234,50M", "used = -M", "used = 5K", "used = 1.2.3M", "used = M" and "unused = 5.00M"; "used = 12M" gives 12.0 and "total = 9.00G  used = 2.00G  free = 7.00G" gives 2048.0.
- `read_host` with a fake `run` that returns code 0 and "used = " for both commands gives None twice.
- `read_host` with a fake `run` that raises `UnicodeDecodeError("utf-8", b"\xff", 0, 1, "x")`, and one that raises `subprocess.TimeoutExpired("sysctl", 5)`, gives None twice.
- The two commands, recorded by a fake `run`, are exactly `["sysctl", "-n", "kern.memorystatus_vm_pressure_level"]` and `["sysctl", "-n", "vm.swapusage"]`, each with `timeout=5`.

## Read only these
- `cat scripts/local-coder/host_stats.py`
- `sed -n 1,20p tests/aiplatform/test_ms3_host_memory.py`

## Boundaries
Edit in place; never rewrite a file you have only partly read. Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
