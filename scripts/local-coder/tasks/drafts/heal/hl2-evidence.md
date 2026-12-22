---
id: hl2-evidence
kind: feature
priority: 35
steps: 40
minutes: 25
data_class: public
depends_on: [hl1-signature]
allowed_paths:
  - scripts/local-coder/heal.py
  - tests/aiplatform/test_factory_heal_evidence.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_heal_evidence.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/heal.py tests/aiplatform/test_factory_heal_evidence.py
  - ruff format --check scripts/local-coder/heal.py tests/aiplatform/test_factory_heal_evidence.py
---
# Self-healing: `evidence` function

## Goal
Write the body of `evidence(check, command, exit_code, output, commit, now)` in
`scripts/local-coder/heal.py` exactly as its docstring says. This builds the 9.3.7 evidence
dict with head and tail of output capped at 4,000 characters each. Create
`tests/aiplatform/test_factory_heal_evidence.py` with the tests below.

## Read only these
- `sed -n '/^def evidence(/,/^def triage(/p' scripts/local-coder/heal.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In the function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it.
- Standard library only. No network, no new files other than the test file.
- Head is the first 4,000 characters of `output`; tail is the last 4,000 characters.
- If `output` is shorter than 4,000 characters, head and tail are both the full output.
- The returned dict has keys: `check`, `command`, `exit_code`, `head`, `tail`, `commit`, `time`.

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
1. `evidence("pytest", "pytest tests/", 1, "E: failed", "abc123", "2026-01-15T10:00:00Z")` returns the correct dict.
2. `head` is the first 4,000 chars of a 10,000-char output.
3. `tail` is the last 4,000 chars of a 10,000-char output.
4. For a 2,000-char output, `head == tail == output`.
5. For an empty string, `head == tail == ""`.
6. The dict keys are exactly `check`, `command`, `exit_code`, `head`, `tail`, `commit`, `time`.
7. `exit_code` is an int, not a string.
8. `head` and `tail` are at most 4,000 characters each.
9. Hypothesis: for any output string `s`, `len(evidence("x", "y", 1, s, "z", "t")["head"]) <= 4000` and `len(evidence("x", "y", 1, s, "z", "t")["tail"]) <= 4000`. `max_examples=100`.

## Done when
Every command under `checks` passes.
