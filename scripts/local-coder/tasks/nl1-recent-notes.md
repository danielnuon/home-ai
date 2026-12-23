---
id: nl1-recent-notes
kind: feature
risk: R2
priority: 8
steps: 50
minutes: 35
data_class: public
allowed_paths:
  - src/aiplatform/aivault/listings.py
  - tests/aiplatform/test_nl1_recent_notes.py
checks:
  - python -m pytest -q tests/aiplatform/test_nl1_recent_notes.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/listings.py tests/aiplatform/test_nl1_recent_notes.py
  - ruff format --check src/aiplatform/aivault/listings.py tests/aiplatform/test_nl1_recent_notes.py
  - mypy --follow-imports=silent src/aiplatform/aivault/listings.py
  - pydoclint src/aiplatform/aivault/listings.py
---
# Vault service: list the newest captures and drafts

## Goal
Write the body of `recent_notes` in src/aiplatform/aivault/listings.py exactly as its docstring says, and create tests/aiplatform/test_nl1_recent_notes.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import migrate`, then `migrate.FOLDERS`). Remove the `_ = ...` and `_not_written(...)` lines and the trailing `# noqa: DOC502 ...` comment of each function you finish. Leave `_not_written` defined: `brief_notes` still calls it.

How: the `notes` table has `rel`, `title`, `area` and `mtime` (seconds). Match the folder with `substr(rel, 1, ?) = ?` on `folder + "/"`; no `LIKE`, and nothing from `folder` in the SQL text. Leave out `hidden_areas` in the SQL, before `LIMIT`: `(area IS NULL OR area NOT IN (?, ...))` with one `?` per slug, and no such condition when there are none. Order by `mtime DESC, rel`. `written` is `datetime.fromtimestamp(mtime, UTC).isoformat(timespec="seconds")`.

## Tests
Build an `Index(sqlite3.connect(":memory:", isolation_level=None))`, call `migrate()`, and add notes with `index.upsert(Note(...), "body", mtime)`.
- Newest first; two notes with the same time are sorted by `rel`.
- `drafts-old/x.md`, `projects/drafts/x.md` and `captures/x.md` are not in the answer for `drafts`.
- 31 notes give 30, and the oldest is the one left out.
- A note without an area gives `""`; each entry has exactly the four keys; `written` for `mtime=0` is `1970-01-01T00:00:00+00:00`.
- 31 newer notes in area `health` and one older in `home-yard`, with `("health",)` hidden: only the older one. Without an area and with an unknown area: both listed. Nothing hidden: all kept up to the limit.
- A title of 5,000 characters comes back with 120.
- `ValueError` for `notes`, `""`, `captures/` and `Drafts`.
- An empty index gives `[]`.

## Read only these
- `cat src/aiplatform/aivault/listings.py`
- `sed -n 14,50p src/aiplatform/vault/index.py`
- `sed -n 56,80p src/aiplatform/vault/notes.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
