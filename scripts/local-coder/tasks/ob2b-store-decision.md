---
id: ob2b-store-decision
kind: feature
risk: R2
priority: 4
steps: 40
minutes: 35
data_class: public
depends_on: [ob2a-store-request]
allowed_paths:
  - scripts/local-coder/outbox.py
  - tests/aiplatform/test_ob2b_store_decision.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob2b_store_decision.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/outbox.py tests/aiplatform/test_ob2b_store_decision.py
  - ruff format --check scripts/local-coder/outbox.py tests/aiplatform/test_ob2b_store_decision.py
  - mypy --follow-imports=silent scripts/local-coder/outbox.py
  - pydoclint scripts/local-coder/outbox.py
---
# Queue: store an approval or a cancel

## Goal
Add one private function to scripts/local-coder/outbox.py, above `collect`, with a docstring: `_store_decision(folder: Path, kind: str, text: str) -> bool`. Change nothing else. It catches no OSError, except where step 1 says so.
1. The target is `folder / kind`. When it exists (`os.path.lexists`), return False if `kind` is "cancelled.json", or if `_read_text(target)` equals `text`. A ValueError or OSError from that read counts as different.
2. Unlink a leftover `folder / f".new-{kind}"`, write that file with `_write_new(path, text)`, `os.replace` it to the target, and return True.
`_read_text` and `_write_new` are already there.
Change outbox.py only with a short python3 script that replaces or inserts the few lines named here. Never write the whole file again: its docstrings are pinned by a test.

## Tests
Create tests/aiplatform/test_ob2b_store_decision.py: plain test functions, at most 120 lines. Copy the `LOCAL_CODER` and `sys.path.insert` lines of tests/aiplatform/test_factory_contracts.py, then `import outbox`.
- A new approval is stored and gives True; the same text again gives False; another text replaces it and gives True. No `.new-` name is left.
- A second cancel gives False and keeps the first file's bytes, also with other text.
- An approved.json that is a symbolic link to a file: replaced by a real file, and the link's target keeps its bytes. The same for one that is not UTF-8.
- A leftover `.new-approved.json` doesn't block it.
- `os.replace` patched to raise OSError: the error comes out and the old approval keeps its bytes.

## Read only these
- `sed -n '/^import /p;/^from /p;/^def _read_text/,/^def _no_repeats/p;/^def _write_new/,/^def _store_request/p' scripts/local-coder/outbox.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
