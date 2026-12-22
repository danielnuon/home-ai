---
id: hl1-signature
kind: feature
priority: 35
steps: 40
minutes: 25
data_class: public
depends_on: []
allowed_paths:
  - scripts/local-coder/heal.py
  - tests/aiplatform/test_factory_heal_signature.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_heal_signature.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/heal.py tests/aiplatform/test_factory_heal_signature.py
  - ruff format --check scripts/local-coder/heal.py tests/aiplatform/test_factory_heal_signature.py
---
# Self-healing: `signature` function

## Goal
Write the body of `signature(check, first_error)` in `scripts/local-coder/heal.py` exactly as
its docstring says. This is the dedup key for failed checks (spec v2 9.3.7): it normalizes the
first error line by removing numbers, /tmp paths, hex ids and times, then returns the first 16
hex chars of the SHA-256 digest of the check name plus the normalized line. Create
`tests/aiplatform/test_factory_heal_signature.py` with the tests below.

## Read only these
- `sed -n '1,/^def signature(/p' scripts/local-coder/heal.py` (module docstring and the stub).
- `sed -n '/^def signature(/,/^def evidence(/p' scripts/local-coder/heal.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In the function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Normalization: remove sequences of digits, paths starting with `/tmp/`, hex ids
  (`[0-9a-fA-F]{8,}`), and ISO-8601 timestamps (`\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}`).
- The digest is `hashlib.sha256((check + normalized).encode()).hexdigest()[:16]`.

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
1. `signature("pytest", "E: test_foo failed")` returns the correct 16-char hex digest.
2. `signature("pytest", "E: test_foo failed at line 42")` — the `42` is removed before hashing.
3. `signature("pytest", "E: test_foo failed at /tmp/build.log")` — the `/tmp/...` path is removed.
4. `signature("pytest", "E: test_foo failed at abc12345")` — the hex id is removed.
5. `signature("pytest", "E: test_foo failed at 2026-01-15T10:30:00")` — the timestamp is removed.
6. Two calls with the same check and different normalized lines produce different signatures.
7. Two calls with the same check and lines that normalize identically produce the same signature.
8. `signature("ruff", "E: syntax error")` returns a different signature from `signature("pytest", "E: syntax error")`.
9. Hypothesis: for any two strings `a` and `b` where `a != b`, `signature("x", a) != signature("x", b)` (injectivity of the hash on distinct inputs). `max_examples=100`.

## Done when
Every command under `checks` passes.
