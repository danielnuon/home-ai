---
id: ct1-list-captures
kind: feature
risk: R2
priority: 8
steps: 50
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/jobs/captures.py
  - tests/aiplatform/test_ct1_list_captures.py
checks:
  - python -m pytest -q tests/aiplatform/test_ct1_list_captures.py
  - ruff check src/aiplatform/jobs/captures.py tests/aiplatform/test_ct1_list_captures.py
  - ruff format --check src/aiplatform/jobs/captures.py tests/aiplatform/test_ct1_list_captures.py
  - mypy --follow-imports=silent src/aiplatform/jobs/captures.py
  - pydoclint src/aiplatform/jobs/captures.py
---
# Captures: list their names for the queue

## Goal
Notes saved with Capture stay in the captures folder until someone files them. The queue will start a daily job that proposes where each belongs; first it needs their names. Create the new file src/aiplatform/jobs/captures.py, run by the queue as the Owner: `python -I -m aiplatform.jobs.captures`. The module docstring says that it reads names only, never a note's text.

1. `names(client: AivaultClient) -> dict[str, list[str]]`: for `public` and `internal`, `client.list(cls, "captures")`. Keep only names that are text and fully match `[a-z0-9][a-z0-9-]{0,120}\.md`, sorted. Result: `{"public": [...], "internal": [...]}`. `DataClass.RESTRICTED` is never asked for.
2. `main(argv: list[str] | None = None) -> int`: `argparse` with `--socket` (a path, optional). Writes one JSON line with `sys.stdout.write`: `{"ok": true, "names": {...}}` and returns 0, or, on `VaultCallError`, `OSError` or `ValueError`, `{"ok": false, "error": "The vault service isn't answering."}` and returns 1. The caught error's own text is never printed.
3. `if __name__ == "__main__": raise SystemExit(main())`.

## Tests
Create tests/aiplatform/test_ct1_list_captures.py.
Use a fake client that records its calls.
- Both classes are listed once each, with folder `captures`; restricted is never asked for.
- Names that are kept: `2026-12-23-gutter-ab12cd.md`. Left out: `../x.md`, `a/b.md`, `Upper.md`, `x.txt`, a name with a line break, a number, and an answer whose `names` is missing or not a list (that class gives `[]`).
- `main` with `AivaultClient.list` patched prints exactly one line that is that JSON, and returns 0; with a `VaultCallError("forbidden", "secret words")` it returns 1 and "secret" is not in the output.

## Read only these
- `sed -n '/^class VaultCallError/,/^@dataclass/p' src/aiplatform/aivault/client.py`
- `grep -n "    def list" -A3 src/aiplatform/aivault/client.py`
- `grep -n "def job_list" -A17 src/aiplatform/aivault/service.py`

## Boundaries
Only the listed paths. Never edit a test_*contracts.py file, or a docstring or constant it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or a search query, in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
All checks pass.
