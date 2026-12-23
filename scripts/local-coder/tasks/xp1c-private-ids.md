---
id: xp1c-private-ids
kind: feature
risk: R2
priority: 4
steps: 80
minutes: 45
data_class: public
replaces: [xp1a-private-ids]
allowed_paths:
  - scripts/local-coder/export_privacy.py
  - tests/aiplatform/test_xp1a_private_ids.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp1a_private_ids.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1a_private_ids.py
  - ruff format --check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1a_private_ids.py
  - mypy --follow-imports=silent scripts/local-coder/export_privacy.py
  - pydoclint scripts/local-coder/export_privacy.py
---
# Export privacy: private jobs and neutral ids

## Goal
Write the bodies of `is_private`, `private_ids`, `neutral_id` and `export_id` in scripts/local-coder/export_privacy.py, exactly as their docstrings say. Delete only those four functions' `_ = ...` and `_not_written(...)` lines. Do not touch `load_salt` (another task writes it) or any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Leave `_not_written` defined. Standard library only (`hashlib`, `hmac`); put imports at the top. This handles private data: an independent reviewer reads every line.

Create tests/aiplatform/test_xp1a_private_ids.py. Start it with these lines, then `import export_privacy`:

```python
import sys
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
```

Made-up ids only. Tests:
- `is_private`: `{"data_class": "public"}` is not private; `{}`, `{"data_class": None}`, `"Public"`, `"internal"`, `"restricted"`, `"unknown"` are private; `{"data_class": "public", "was_private": True}` is private.
- `private_ids`: a public task depending on a restricted one is private; a chain public -> public -> restricted makes both public tasks private; a public task depending on an id with no record is private; an unrelated public task is not; a cycle between two public tasks terminates and adds neither.
- `neutral_id("zq-1", b"k" * 32)` equals the documented hmac expression computed in the test, starts with `"private-"`, has 12 lowercase hex characters after it, is stable, and differs for another key or id.
- `export_id`: a known public id stays; a known private id and an unknown id both become their neutral ids.

## Read only these
- `sed -n 19,32p scripts/local-coder/export_privacy.py`
- `sed -n 51,87p scripts/local-coder/export_privacy.py`
- `sed -n 115,148p scripts/local-coder/export_privacy.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
