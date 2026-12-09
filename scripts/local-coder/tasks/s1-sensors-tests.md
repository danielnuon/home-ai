---
id: s1-sensors-tests
kind: tests
priority: 40
allowed_paths:
  - tests/aiplatform/test_operations_sensors.py
checks:
  - python -m pytest -q tests/aiplatform/test_operations_sensors.py
  - ruff check tests/aiplatform/test_operations_sensors.py
  - ruff format --check tests/aiplatform/test_operations_sensors.py
---
# Test the watchdog's host readings

## Goal
`src/aiplatform/operations/sensors.py` reads memory pressure, swap, thermal state, drive use and
service sockets for the watchdog (spec 12.4). Only 46% of it is tested. Write its tests with
fixed command output; do not change the module.

## How to work
- Read only `src/aiplatform/operations/sensors.py`. Do not read other files.
- Write the file in two parts (command parsers, then drives and sockets), running pytest after
  each. About 12 short tests.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
Create `tests/aiplatform/test_operations_sensors.py` (one-line module docstring naming spec
12.4, plain functions with `-> None` and one-line docstrings). Import
`from aiplatform.operations import sensors`. Fake command output with
`monkeypatch.setattr(sensors, "_run", lambda *cmd: "<text>")`.

Cover:
- `memory_level`: `"1\n"`, `"2"`, `"4"` give normal, warning, critical; `"3"`, `""` and
  `"abc"` give unknown (`pytest.mark.parametrize`).
- `swap_gb`: `"total = 2048.00M  used = 1536.00M  free = 512.00M  (encrypted)"` gives 1.5;
  text without `used =` gives 0.0.
- `thermal_state`: `"Thermal warning level: serious"` gives serious (any case);
  `"Note: No thermal warning level has been recorded"` gives nominal; `"level: hot"` and `""`
  give unknown.
- `_run` itself returns `""` for a command that does not exist (`"/nonexistent/cmd"`).
- `drive_use`: on `tmp_path` returns a `Drive` with the given id and name and
  `0 <= used_pct <= 100`; with `shutil.disk_usage` monkeypatched to return
  `shutil._ntuple_diskusage(total=100 * 1024**3, used=25 * 1024**3, free=75 * 1024**3)` it gives
  `used_pct == 25.0`, `free_gb == 75.0`, `size_gb == 100.0`; a missing path gives None.
- `socket_answers`: False for a path with no socket; True for a listening Unix socket made in
  the test (`socket.socket(socket.AF_UNIX)`, `bind` to a short path under
  `tempfile.mkdtemp(dir="/tmp")` because socket paths are limited to about 100 bytes,
  `listen(1)`, closed afterwards).
- `internet_up`: with `sensors.INTERNET_CHECK_HOSTS` monkeypatched to `()` it is False (no
  network is used).
- `read_all`, with every reader monkeypatched (`memory_level`, `swap_gb`, `thermal_state`,
  `owner_session`, `socket_answers`, `internet_up`, and `os.path.ismount` to False): returns
  `Readings` with those values, `drive_mounted is False`, one drive (internal), and
  `colima_up is None` when `owner_session` gives False.

## Edge cases
No file in `docs/quality/edge-cases/` covers command parsing; the unknown/empty inputs above are
the list.

## Do not
Change `sensors.py` or any other file. No real network, sysctl or pmset calls.

## Done when
Every command under `checks` passes.
