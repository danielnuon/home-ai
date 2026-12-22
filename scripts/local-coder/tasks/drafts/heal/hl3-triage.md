---
id: hl3-triage
kind: feature
priority: 35
steps: 35
minutes: 20
data_class: public
depends_on: [hl2-evidence]
allowed_paths:
  - scripts/local-coder/heal.py
  - tests/aiplatform/test_factory_heal_triage.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_heal_triage.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/heal.py tests/aiplatform/test_factory_heal_triage.py
  - ruff format --check scripts/local-coder/heal.py tests/aiplatform/test_factory_heal_triage.py
---
# Self-healing: `triage` function

## Goal
Write the body of `triage(output, patterns)` in `scripts/local-coder/heal.py` exactly as its
docstring says. This classifies a failure as infrastructure or real by matching the output
against a list of patterns. Create `tests/aiplatform/test_factory_heal_triage.py` with the
tests below.

## Read only these
- `sed -n '/^def triage(/,/^def next_action(/p' scripts/local-coder/heal.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In the function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it.
- Standard library only. No network, no new files other than the test file.
- Match each pattern as a case-insensitive substring of the output. Return `"infra"` on the
  first match, `"real"` if no pattern matches.

## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "heal.py"
_SPEC = importlib.util.spec_from_file_location("heal_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
heal = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = heal
_SPEC.loader.exec_module(heal)
```

## Tests to write
1. `triage("network unreachable", ["network unreachable"])` returns `"infra"`.
2. `triage("Connection Refused by server", ["connection refused"])` returns `"infra"` (case-insensitive).
3. `triage("test_foo failed", ["network unreachable"])` returns `"real"`.
4. `triage("test_foo failed", [])` returns `"real"`.
5. `triage("404 Not Found on mirror", ["404 Not Found", "network unreachable"])` returns `"infra"` (first match).
6. `triage("timeout with no test output", ["timeout with no test output"])` returns `"infra"`.
7. `triage("runner lost connection", ["runner lost"])` returns `"infra"`.
8. `triage("no space left on device", ["no space left on device"])` returns `"infra"`.
9. Hypothesis: for any output `o` and pattern list `p` where `p` is non-empty, `triage(o, p)` is either `"infra"` or `"real"`. `max_examples=100`.

## Done when
Every command under `checks` passes.
