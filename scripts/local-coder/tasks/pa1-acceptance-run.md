---
id: pa1-acceptance-run
kind: feature
risk: R2
priority: 9
steps: 60
minutes: 40
data_class: public
depends_on: [pa1a-probe-and-wait]
allowed_paths:
  - src/aiplatform/vault/acceptance.py
  - tests/aiplatform/test_pa1_acceptance_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_pa1_acceptance_run.py tests/aiplatform/test_pa1a_probe_and_wait.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/acceptance.py tests/aiplatform/test_pa1_acceptance_run.py
  - ruff format --check src/aiplatform/vault/acceptance.py tests/aiplatform/test_pa1_acceptance_run.py
  - mypy --follow-imports=silent src/aiplatform/vault/acceptance.py
  - pydoclint src/aiplatform/vault/acceptance.py
---
# Phase 2 acceptance: edits show, restricted stays out

## Goal
Write the body of `run` in src/aiplatform/vault/acceptance.py exactly as its docstring says. The helpers `_probe`, `_wait` and `_found` from the task before are in the file: use them and don't change them. Delete only the `_ = ...` and `_not_written(...)` lines of `run` and its `# noqa: DOC502 ...` comment. Leave `main` and `_not_written` alone. Import `from aiplatform.aivault.client import VaultCallError`.

How:
- Check the token with `re.fullmatch("[a-z0-9]{8,32}", token)` before anything is written.
- Keep a list of the files this run made; `finally` removes each with `Path.unlink(missing_ok=True)`.
- One private function per check, each returning a `Check`; the order and the names are in the docstring.
- Details of a failed check are fixed words: `not seen`, `found`, `not refused`, `still there`, or the error's `code`.
- `restricted stays out`: sleep until `SEEN_WITHIN_S` has passed since the restricted note was written, then search internal and public.

## Tests
Create tests/aiplatform/test_pa1_acceptance_run.py. A fake vault with a clock you control: `search` reads the probe files in `tmp_path` (folders `internal/notes` and `restricted/notes`), but shows a new or removed file only after `lag` seconds of that clock. It raises `VaultCallError("forbidden", "")` for the restricted class. `sleep` moves the clock.
1. `lag` 2: five checks, all ok, in order, with the docstring's names; the first detail is `2.0 s`.
2. `lag` 11: `edit shows` fails with `not seen`; five checks are still there.
3. A fake that also finds the restricted note from an internal search fails `restricted stays out` with `found`. The same for public.
4. A fake that answers restricted searches, and one that answers restricted reads, fail only that check, with `not refused`.
5. A fake that raises `VaultCallError("unavailable", "")` everywhere fails all five with `unavailable`.
6. After every case above, and after a fake that raises `RuntimeError`, no probe file is left.
7. When `restricted/notes/acceptance-<token>.md` already exists: `OSError`, that file is unchanged and the internal probe is gone.
8. `ValueError` for the tokens `short`, `UPPERCASE1`, `../../../x`, `abcdefgh\n` and 33 letters; nothing is written.

## Read only these
- `sed -n '/^class Vault/,/^def main/p' src/aiplatform/vault/acceptance.py`
- `sed -n '/^class VaultCallError/,/^        self.message/p' src/aiplatform/aivault/client.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names that are there stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path, id or text in an error message or a log unless a docstring says so. An independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
