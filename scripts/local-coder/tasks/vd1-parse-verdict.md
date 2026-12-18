---
id: vd1-parse-verdict
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
allowed_paths:
  - scripts/local-coder/verdict.py
  - tests/aiplatform/test_factory_verdict.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_verdict.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/verdict.py tests/aiplatform/test_factory_verdict.py
  - ruff format --check scripts/local-coder/verdict.py tests/aiplatform/test_factory_verdict.py
---
# Reviewer verdict: write `parse_verdict`

## Goal
Write the bodies of `parse_verdict` in `scripts/local-coder/verdict.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `probe_module` and `blocks` as they are (task vd2).
Create `tests/aiplatform/test_factory_verdict.py` with the tests below.

## Read only these
- `cat scripts/local-coder/verdict.py` (about 130 lines).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Find fenced blocks by scanning lines: a line exactly ```` ```json ```` opens, the next line exactly ```` ``` ```` closes; keep the last complete block.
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
1. A clean approve with no findings or probes, as bare JSON and inside prose with a ```` ```json ```` block.
2. Two fenced blocks: the last one wins.
3. Extra key, missing key, or `verdict: "maybe"` raise `VerdictError`.
4. Finding refusals: `file` `"/etc/x"`, `"a/../b"`, `"a\\b"`, `""`; `line` `0`, `True`, `"3"`; severity `"major"`; `why` empty or 501 chars.
5. Probe refusals: name `"check_x"`, `"test_X"`, duplicate names; code without `def <name>(`; code of 4001 chars.
6. 31 findings or 11 probes raise.
7. `approve` with a `blocking` finding raises; `approve` with a `minor` finding passes.
8. A reply of 60_001 chars raises without parsing; invalid JSON raises `VerdictError` (not `json.JSONDecodeError`).
9. A valid `changes` verdict returns tuples of `Finding` and `Probe` with the given values.

## Done when
Every command under `checks` passes.
