---
id: vm18-check-docstrings
kind: fix
risk: R2
priority: 15
steps: 60
minutes: 35
data_class: public
depends_on: [vm13-readback-results]
allowed_paths:
  - src/aiplatform/vault/migration_check.py
  - tests/aiplatform/test_vm7_dry_run_summary.py
  - tests/aiplatform/test_vm3_count_manifest.py
checks:
  - python -m pytest -q tests/aiplatform/test_vm3_count_manifest.py tests/aiplatform/test_vm4_verify_readback.py tests/aiplatform/test_vm6_render_inventory.py tests/aiplatform/test_vm7_dry_run_summary.py tests/aiplatform/test_vm8_readback_audit.py
  - pydoclint src/aiplatform/vault/migration_check.py
  - ruff check src/aiplatform/vault/migration_check.py tests/aiplatform/test_vm7_dry_run_summary.py tests/aiplatform/test_vm3_count_manifest.py
  - ruff format --check src/aiplatform/vault/migration_check.py tests/aiplatform/test_vm7_dry_run_summary.py tests/aiplatform/test_vm3_count_manifest.py
---
# Migration checks: finish the dry-run guard and the docstrings

## Findings from review
1. `dry_run_summary` accepts a text that is not a string, then fails with a raw `AttributeError`. A
   text with a lone surrogate fails with `UnicodeEncodeError`, which carries the note's text. Every
   other function in the file answers with the generic `MigrationError`.
2. `pydoclint src` fails: DOC502 on `dry_run_summary` (no `raise` in its body) and DOC503 on
   `check_notes` (its docstring lists `Exception`, which the body never raises itself).

## Read only these
- `grep -n "^def " src/aiplatform/vault/migration_check.py`, then only `dry_run_summary` and `check_notes`
- `sed -n 1,30p tests/aiplatform/test_vm7_dry_run_summary.py`
- `sed -n 1,25p tests/aiplatform/test_vm3_count_manifest.py`

## Do
1. In `dry_run_summary`, after `manifest(materialized)`, add up the byte lengths in a loop. A text that
   is not a `str`, or that `text.encode("utf-8")` refuses with `UnicodeEncodeError`, raises
   `MigrationError(_GENERIC_MESSAGE) from None`. The result for valid notes stays the same. Say so in
   the `Raises` section.
2. In `check_notes`, remove the `Exception:` entry from `Raises`. Say in the description instead that
   an exception from `read_text` passes through unchanged. Do not change its code.

## New tests
In test_vm7_dry_run_summary.py:
- a valid note followed by one whose text is `None`: `MigrationError`;
- a valid note followed by one whose text is `"secret-sentinel\ud800"`: `MigrationError`, and neither
  `str(error)` nor `error.__cause__` holds the text;
- the result for one valid note has `version` equal to exactly 1.

In test_vm3_count_manifest.py:
- a three-item tuple raises `MigrationError`;
- a four-item list (not a tuple) raises `MigrationError`.

## Boundaries
Change nothing else. No database, file or network access. Made-up values only.

## Done when
Every check above passes in /work. Then submit.
