---
id: ms3-host-memory
kind: feature
risk: R1
priority: 2
steps: 50
minutes: 35
data_class: public
allowed_paths:
  - scripts/local-coder/host_stats.py
  - tests/aiplatform/test_ms3_host_memory.py
tests:
  - tests/aiplatform/test_ms3_host_memory.py
checks:
  - python -m pytest -q -p no:cacheprovider tests/aiplatform/test_ms3_host_memory.py
  - ruff check scripts/local-coder/host_stats.py tests/aiplatform/test_ms3_host_memory.py
  - ruff format --check scripts/local-coder/host_stats.py tests/aiplatform/test_ms3_host_memory.py
  - mypy --follow-imports=silent scripts/local-coder/host_stats.py
  - pydoclint scripts/local-coder/host_stats.py
---
# Read the Mac's memory pressure and swap (new module)

## Why
The agent count must step down on memory pressure or growing swap (ADR-0002). The queue runs on
the Mac as the Owner, so it can read both with two macOS commands.

## Create scripts/local-coder/host_stats.py
Start with a module docstring saying what it is for. Then:
```python
def parse_pressure_level(text: str) -> int | None: ...
def parse_swap_used_mb(text: str) -> float | None: ...
def read_host(run: Callable[..., Any] = subprocess.run) -> dict[str, int | float | None]: ...
```
- `parse_pressure_level`: the text is the output of `sysctl -n kern.memorystatus_vm_pressure_level`,
  a whole number. Return 1 (normal), 2 (warning) or 4 (critical) when the stripped text is one of
  those; otherwise None.
- `parse_swap_used_mb`: the text is the output of `sysctl -n vm.swapusage`, for example
  `total = 2048.00M  used = 1234.50M  free = 813.50M  (encrypted)`. Return the number after
  `used = ` in megabytes as a float (a `G` suffix means times 1024); None when it isn't there.
- `read_host`: runs both commands with `run([...], capture_output=True, text=True, check=False,
  timeout=5)`; returns `{"pressure_level": ..., "swap_used_mb": ...}`. A non-zero return code,
  `OSError` or `subprocess.TimeoutExpired` makes that one value None. It never raises.
Every function has a docstring with Args and Returns.

## Tests (new file)
Load the module with importlib from scripts/local-coder (as other queue tests do). parse_pressure_level:
"1\n" -> 1, "2" -> 2, "4" -> 4, "3" -> None, "" -> None, "x" -> None. parse_swap_used_mb: the example
-> 1234.5; "used = 1.50G" -> 1536.0; "used = 0.00M" -> 0.0; "nothing" -> None. read_host with a fake
`run` returning those outputs -> both values; a fake raising OSError -> both None; a fake returning
returncode 1 for the swap command only -> swap None, pressure set.
