---
id: ap1-name-failed-check
kind: feature
risk: R2
priority: 7
steps: 55
minutes: 40
data_class: public
allowed_paths:
  - src/aiplatform/release/applier.py
  - tests/aiplatform/test_ap1_name_failed_check.py
checks:
  - python -m pytest -q tests/aiplatform/test_ap1_name_failed_check.py tests/aiplatform/test_release.py
  - ruff check src/aiplatform/release/applier.py tests/aiplatform/test_ap1_name_failed_check.py
  - ruff format --check src/aiplatform/release/applier.py tests/aiplatform/test_ap1_name_failed_check.py
  - mypy --follow-imports=silent src/aiplatform/release/applier.py
  - pydoclint src/aiplatform/release/applier.py
---
# Updates: name the check that failed

## Goal
When an install rolls back, Brain only says "A check failed". The installer's log says which one: lines that start with two spaces and `FAIL`. In src/aiplatform/release/applier.py:
1. Add a private function `_failed_check(log: Path) -> str`. It reads at most the last 65,536 bytes of the log, decoded with `errors="replace"`, and takes the first line that matches `r" +FAIL +(\S.*)"` in full. From that text it removes characters that are not printable, and replaces every match of `r"(?:/(?:Users|var|private|tmp|opt|Volumes|home)/|~/)[^\s),]*"` with "a file". It returns at most 160 characters, stripped; "" when there is no such line or the log can't be read (`OSError`).
2. In `_roll_back`, call it before the rollback's `_installer`, because the rollback writes to the same log. When it is not empty, the message of the "rolled_back" status starts with `f"This check failed: {check}. The previous release is back in place. Nothing else changed."`; otherwise it stays as it is.
Nothing else changes: not the audit events, not the "failed" message, not what is installed.

## Tests
Create tests/aiplatform/test_ap1_name_failed_check.py.
Use the `bench` fixture and helpers of tests/aiplatform/test_release.py (import what you need from tests.aiplatform.test_release).
- `_failed_check` on made-up logs: two FAIL lines give the first; "ok" lines and a line with FAIL in the middle give ""; control characters are gone; "(see /Users/someone/x.log)" becomes "(see a file)"; 300 characters are cut to 160; a FAIL line older than the last 65,536 bytes isn't found and doesn't raise; bytes that aren't UTF-8 don't raise; a missing log gives "".
- An install that fails after its log got "  FAIL    the gate does not answer": the status is "rolled_back", and its message names that check. A FAIL line written during the rollback isn't the one named.
- An install that fails without such a line: the message is the old one.
- Every existing test in test_release.py still passes unchanged.

## Read only these
- `sed -n '/    def _roll_back(/,/^def serve/p' src/aiplatform/release/applier.py`
- `sed -n '/^import /p;/^from /p' src/aiplatform/release/applier.py`
- `sed -n '/^fail()/p;/^ok()/p' scripts/install/install.sh`
- `sed -n 41,57p tests/aiplatform/test_release.py`
- `sed -n 78,170p tests/aiplatform/test_release.py`
- `sed -n 248,257p tests/aiplatform/test_release.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
