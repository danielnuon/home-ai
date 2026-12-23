---
id: vh2-history-loop
kind: feature
risk: R2
priority: 8
steps: 60
minutes: 40
data_class: public
gates: [done:vh1-vault-history, done:bv1b-brief-op]
allowed_paths:
  - src/aiplatform/aivault/__main__.py
  - tests/aiplatform/test_vh2_history_loop.py
checks:
  - python -m pytest -q tests/aiplatform/test_vh2_history_loop.py tests/aiplatform/test_vh1_vault_history.py
  - ruff check src/aiplatform/aivault/__main__.py tests/aiplatform/test_vh2_history_loop.py
  - ruff format --check src/aiplatform/aivault/__main__.py tests/aiplatform/test_vh2_history_loop.py
  - mypy --follow-imports=silent src/aiplatform/aivault/__main__.py
  - pydoclint src/aiplatform/aivault/__main__.py
---
# Vault service: save the notes' history every 15 minutes

## Goal
Run `history.snapshot` (src/aiplatform/aivault/history.py, already in your checkout) from the vault service.

In src/aiplatform/aivault/__main__.py:
1. `HISTORY_EVERY_S = 900.0` with a docstring.
2. `history_forever(root: Path, stop: threading.Event, every: float, snap: Callable[[Path, datetime], bool] = history.snapshot) -> None`, written like `index_forever`: until `stop` is set, call `snap(root, datetime.now(UTC))`, then `stop.wait(every)`. An exception never ends the loop. Log `"note history failed: %s"` with the message for a `HistoryError` and with only the exception's type name for any other, because another error's text can hold a note's path; no traceback. Log only when the text differs from the last failure's, so a Mac without git gets one line and not one every 15 minutes; a run that works resets that.
3. `main` starts it in its own daemon thread, right after the indexer's, so a slow first run never holds up indexing or an answer.
4. The module docstring says that a second thread keeps a local history of the notes.

## Tests
Create tests/aiplatform/test_vh2_history_loop.py.
Use a fake `snap` that records its calls and sets `stop` after the last one, and `every=0`.
- It is called with the root and a UTC time, again after a failure, and not after `stop` is set.
- `HistoryError("add failed with 128")` three times in a row gives one log line; then a run that works and the same error again gives a second one.
- `OSError("/Users/x/secret-note.md")`: the log holds `OSError` and not `secret-note`.
- `main` starts it: patch `JsonLineServer`, `VaultService`, `GateClient`, `AuditClient`, `pwd.getpwnam`, `index_forever` and `history_forever`, and check that `history_forever` got the `--root` given.

## Read only these
- `sed -n 1,45p src/aiplatform/aivault/__main__.py`
- `sed -n '/^def main/,$p' src/aiplatform/aivault/__main__.py`
- `grep -n "^class HistoryError\|^def snapshot" -A6 src/aiplatform/aivault/history.py`

## Boundaries
Only the listed paths. Never edit a test_*contracts.py file, or a docstring or constant it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or a search query, in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
All checks pass.
