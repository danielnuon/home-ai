---
id: hl1-signature
kind: feature
risk: R1
priority: 7
steps: 70
minutes: 45
data_class: public
gates: [qgates-merged]
allowed_paths:
  - scripts/local-coder/heal.py
  - tests/aiplatform/test_hl1_signature.py
checks:
  - python -m pytest -q tests/aiplatform/test_hl1_signature.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/heal.py tests/aiplatform/test_hl1_signature.py
  - ruff format --check scripts/local-coder/heal.py tests/aiplatform/test_hl1_signature.py
  - mypy --follow-imports=silent scripts/local-coder/heal.py
  - pydoclint scripts/local-coder/heal.py
---
# Self-healing helpers: `normalize` and `signature`

## Goal
Write the bodies of `normalize` and `signature` in scripts/local-coder/heal.py, exactly as the docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines and its `# noqa: DOC502 ...` comment if it has one. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Standard library only. Leave `_not_written` defined: other functions still call it.

Create tests/aiplatform/test_hl1_signature.py. Load the module the way tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import heal`. Tests:
- "run at 2026-12-01T10:30:00Z" and "run at 2026-12-01 10:30:00.123+02:00" both normalize to "run at <time>".
- "see /tmp/pytest-of-x/a.log now" gives "see <tmp> now"; a /private/var/folders/ path gives <tmp> too.
- "commit deadbeef12 failed" gives "commit <hex> failed" (7+ hex with a digit); "abcdefab" (no digit) stays as is and "facade" stays.
- "line 42 col 7" gives "line <n> col <n>"; the order matters: a time is never turned into <n> pieces.
- Leading and trailing spaces are stripped.
- signature("pytest", "x") equals the documented sha256 expression computed in the test, and is 16 lowercase hex characters.
- Lines differing only in a number, a /tmp path or a time give the same signature; different check names give different signatures.
- signature("ab", "c") differs from signature("a", "bc") (the newline separator).
- A Hypothesis property (max_examples=200): normalize is idempotent (normalize(normalize(s)) == normalize(s)) for any text without line breaks.

## Read only these
- `sed -n 1,45p scripts/local-coder/heal.py`
- `sed -n '/^def normalize(/,/^def [a-z]/p' scripts/local-coder/heal.py`
- `sed -n '/^def signature(/,/^def [a-z]/p' scripts/local-coder/heal.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
