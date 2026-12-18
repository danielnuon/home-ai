---
id: vd2-probe-module
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [vd1-parse-verdict]
allowed_paths:
  - scripts/local-coder/verdict.py
  - tests/aiplatform/test_factory_probes.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_probes.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/verdict.py tests/aiplatform/test_factory_probes.py
  - ruff format --check scripts/local-coder/verdict.py tests/aiplatform/test_factory_probes.py
---
# Reviewer verdict: write `probe_module` and `blocks`

## Goal
Write the bodies of `probe_module` and `blocks` in `scripts/local-coder/verdict.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. This task writes the last bodies in the file, so also delete the `_not_written` function and the `NoReturn` import.
Create `tests/aiplatform/test_factory_probes.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/verdict.py` (constants and dataclasses).
- `sed -n '/^def probe_module(/,$p' scripts/local-coder/verdict.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.

## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "verdict.py"
_SPEC = importlib.util.spec_from_file_location("verdict_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
vd = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = vd
_SPEC.loader.exec_module(vd)
```

## Tests to write
1. No probes gives `PROBE_HEADER + "\n"`.
2. Two probes give header, blank line, probe 1, two blank lines, probe 2, one trailing newline (compare the exact string).
3. Leading and trailing blank lines in a probe's code are stripped; inner blank lines are kept.
4. The module text compiles (`compile(text, "probes.py", "exec")`) for two valid probes.
5. `blocks`: `changes` with no findings -> True; `approve`, no findings, 0 probe failures -> False; `approve` with a minor finding and 1 probe failure -> True; `approve`, minor finding, 0 failures -> False.

## Done when
Every command under `checks` passes.
