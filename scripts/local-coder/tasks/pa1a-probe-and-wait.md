---
id: pa1a-probe-and-wait
kind: feature
risk: R2
priority: 9
steps: 50
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/vault/acceptance.py
  - tests/aiplatform/test_pa1a_probe_and_wait.py
checks:
  - python -m pytest -q tests/aiplatform/test_pa1a_probe_and_wait.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/acceptance.py tests/aiplatform/test_pa1a_probe_and_wait.py
  - ruff format --check src/aiplatform/vault/acceptance.py tests/aiplatform/test_pa1a_probe_and_wait.py
  - mypy --follow-imports=silent src/aiplatform/vault/acceptance.py
  - pydoclint src/aiplatform/vault/acceptance.py
---
# Phase 2 acceptance: the probe note and the wait

## Goal
In src/aiplatform/vault/acceptance.py add three private helpers above `run`, each with a full docstring (Args, Returns, Raises). Do not touch `run`, `main` or `_not_written`: the next task, pa1, uses the helpers.

1. `_probe(path: Path, word: str) -> None`: a new note. `os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o660)`, write `f"---\ntype: note\n---\n\n# Acceptance check\n\n{word}\n"`, `os.fsync`. When writing fails after the file was made, remove it and raise the error again. A file that was there before raises `FileExistsError` and is not touched.
2. `_wait(ask: Callable[[], bool], clock: Callable[[], float], sleep: Callable[[float], None]) -> float | None`: seconds until `ask()` was True. It asks at once, then after each `sleep(POLL_S)`, and gives None when `SEEN_WITHIN_S` seconds have passed without it. An answer that comes at exactly `SEEN_WITHIN_S` counts.
3. `_found(vault: Vault, cls: DataClass, word: str, rel: str) -> bool`: whether `vault.search(cls, word, 10)` has a hit whose `rel` equals `rel`. Another note that matches doesn't count. An answer without a `hits` list gives False.

## Tests
Create tests/aiplatform/test_pa1a_probe_and_wait.py. Use a clock you control: `sleep` adds to it.
- `_probe`: the exact text and mode; an existing file raises and keeps its text; a symbolic link raises and its target isn't made; `os.fsync` raising `OSError` (monkeypatch) leaves no file.
- `_wait`: True at once gives 0.0 with no sleep; True once the clock reaches 2.0 gives 2.0; True at exactly 10.0 gives 10.0; True only at 10.5 gives None; never True gives None and ends.
- `_found`: the own path, only another path, no hits, and an answer without `hits`.

## Read only these
- `sed -n 14,64p src/aiplatform/vault/acceptance.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names that are there stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path, id or text in an error message or a log unless a docstring says so. An independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
