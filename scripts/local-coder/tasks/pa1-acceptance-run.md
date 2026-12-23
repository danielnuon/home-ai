---
id: pa1-acceptance-run
kind: feature
risk: R2
priority: 9
steps: 90
minutes: 55
data_class: public
allowed_paths:
  - src/aiplatform/vault/acceptance.py
  - tests/aiplatform/test_pa1_acceptance_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_pa1_acceptance_run.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/acceptance.py tests/aiplatform/test_pa1_acceptance_run.py
  - ruff format --check src/aiplatform/vault/acceptance.py tests/aiplatform/test_pa1_acceptance_run.py
  - mypy --follow-imports=silent src/aiplatform/vault/acceptance.py
  - pydoclint src/aiplatform/vault/acceptance.py
---
# Phase 2 acceptance: edits show, restricted stays out

## Goal
Write the body of `run` in src/aiplatform/vault/acceptance.py exactly as its docstring says, and create tests/aiplatform/test_pa1_acceptance_run.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import migrate`, then `migrate.FOLDERS`). Remove the `_ = ...` and `_not_written(...)` lines and the trailing `# noqa: DOC502 ...` comment of each function you finish. Leave `_not_written` defined: `main` still calls it.

How:
- Make a probe with `os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o660)` and `os.fsync`. Note text: front matter `type: note`, then `# Acceptance check` and the word on its own line. Write no real data.
- Keep a list of the files this run made; `finally` removes each with `Path.unlink(missing_ok=True)`.
- A hit counts only when its `rel` is the probe's own path, not just any hit.
- One private helper polls: `_wait(ask, clock, sleep) -> float | None`, where `ask` returns True once the state is reached. It asks at once, then after each `POLL_S`, and gives up after `SEEN_WITHIN_S`.
- Details for a failed check are fixed words: `not seen`, `found`, `not refused`, `still there`, or the error's `code`.

## Tests
A fake vault with a clock you control: `search` reads the probe files in `tmp_path` (folders `internal/notes`, `restricted/notes`), but shows a change only after `lag` seconds of that clock; it raises `VaultCallError("forbidden", "")` for restricted. `sleep` moves the clock.
1. `lag` 2: five checks, all ok, in the order and with the names of the docstring; the first detail is a time ending in ` s`.
2. `lag` 11: `edit shows` fails with `not seen`; the other checks still run.
3. A fake that also finds the restricted note from an internal search fails `restricted stays out`. The same for public.
4. A fake that answers restricted searches, and one that answers restricted reads, fail only that check.
5. A fake that raises `VaultCallError("unavailable", "")` everywhere fails with `unavailable`; a refusal with a code other than `forbidden` does not count as refused.
6. After every case above, and after a fake that raises `RuntimeError`, no probe file is left.
7. A probe path that already exists: `OSError`, that file is unchanged and the other probe is gone.
8. `ValueError` for the tokens `short`, `UPPERCASE1`, `../../../x`, and 33 letters; nothing is written.

## Read only these
- `sed -n 14,105p src/aiplatform/vault/acceptance.py`
- `sed -n 18,42p src/aiplatform/aivault/client.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
