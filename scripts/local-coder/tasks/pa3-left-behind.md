---
id: pa3-left-behind
kind: feature
risk: R2
priority: 9
steps: 35
minutes: 25
data_class: public
gates: [done:pa2-acceptance-main]
allowed_paths:
  - src/aiplatform/vault/acceptance.py
  - tests/aiplatform/test_pa3_left_behind.py
checks:
  - python -m pytest -q tests/aiplatform/test_pa3_left_behind.py tests/aiplatform/test_pa2_acceptance_main.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/acceptance.py tests/aiplatform/test_pa3_left_behind.py
  - ruff format --check src/aiplatform/vault/acceptance.py tests/aiplatform/test_pa3_left_behind.py
  - mypy --follow-imports=silent src/aiplatform/vault/acceptance.py
  - pydoclint src/aiplatform/vault/acceptance.py
---
# Phase 2 acceptance: say when a test note is left behind

## Goal
In src/aiplatform/vault/acceptance.py, `main` prints `Could not make the test notes` for every `OSError` or `ValueError` from `run`. The error may also come from removing the notes, and then one is still in the vault without a word about it.

After that line, and before `return 1`, look for what is left. For `DataClass.INTERNAL`, then `DataClass.RESTRICTED`: when `class_dir(args.root, cls) / "notes" / f"acceptance-{token}.md"` is there (`os.path.lexists`), print this to stderr, with the class in lower case:

`A test note is left: delete <class>/notes/acceptance-<token>.md in the vault.`

When one is left, the first line is `The check stopped: <class name of the error>` in place of `Could not make the test notes: ...`. With none left it stays as it is. Do not change a docstring, signature or constant: tests/aiplatform/test_pivot_contracts.py pins them.

## Tests
Create tests/aiplatform/test_pa3_left_behind.py. Make both `notes` folders under `tmp_path` with `class_dir`, pass `--root`, and patch `acceptance.run`, `acceptance.os.geteuid` (1000) and `acceptance.client.AivaultClient`. The fake `run` gets `(vault, root, token, *, clock, sleep)`.
- It leaves the restricted note and raises `PermissionError("secret")`: returns 1; stderr is exactly the two lines, with `restricted` and the token, and without `secret`.
- It leaves both: internal comes first.
- It leaves none: stderr is exactly `Could not make the test notes: PermissionError`.
- Another file named `acceptance-other.md` in a folder is not reported.

## Read only these
- `sed -n '/^def main/,$p' src/aiplatform/vault/acceptance.py`
- `sed -n 13,32p src/aiplatform/vault/acceptance.py`

## Boundaries
Only the listed paths. Never edit a test_*contracts.py file. No network, no new packages, only made-up values. Never put an error's text or a note's text in a message.

## Done when
All checks pass.
