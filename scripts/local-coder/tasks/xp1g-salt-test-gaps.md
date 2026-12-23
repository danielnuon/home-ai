---
id: xp1g-salt-test-gaps
kind: fix
risk: R2
priority: 4
steps: 50
minutes: 35
data_class: public
gates: [done:xp1f-salt-write-failures]
allowed_paths:
  - scripts/local-coder/export_privacy.py
  - tests/aiplatform/test_xp1d_load_salt.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp1d_load_salt.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1d_load_salt.py
  - ruff format --check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1d_load_salt.py
  - mypy --follow-imports=silent scripts/local-coder/export_privacy.py
  - pydoclint scripts/local-coder/export_privacy.py
---
# Export privacy: tests that catch a leaked or short key

## Goal
`load_salt` works, but its tests miss faults: the checks that an error never contains the key were removed from five tests, and the short-write test uses a fake that writes everything and only reports 10 bytes.

In tests/aiplatform/test_xp1d_load_salt.py:
1. Add a constant `KEY = b"K7" * 16` and use it (cut to 31 or lengthened to 33 bytes where needed) instead of `b"0" * n` in the tests for 31 bytes, 33 bytes, mode 0o644, symlink and wrong owner. In each, use `pytest.raises(OSError) as exc_info` and assert `"K7K7" not in str(exc_info.value)`. Keep `match="wrong owner"`.
2. In `test_os_write_short` the fake must really write at most 10 bytes: `return real_write(fd, data[:10])`.
3. Parametrize the mode test over 0o644, 0o640, 0o620 and 0o604: each raises OSError.

In `load_salt` (scripts/local-coder/export_privacy.py), only delete two things that then have no use: the `os.lseek(...)` line and the `except OSError: raise` branch. Change nothing else, and no other function.

## Read only these
- `sed -n '/^def load_salt(/,/^def neutral_id(/p' scripts/local-coder/export_privacy.py`
- `cat tests/aiplatform/test_xp1d_load_salt.py`

## Boundaries
Only the listed paths. Remove no test and no assertion. Never edit tests/aiplatform/test_factory_contracts.py. No network, no new packages, only made-up values.

## Done when
All checks pass.
