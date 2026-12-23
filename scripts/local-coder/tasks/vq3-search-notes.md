---
id: vq3-search-notes
kind: feature
risk: R2
priority: 8
steps: 70
minutes: 45
data_class: public
depends_on: [vq2-search-client]
allowed_paths:
  - src/control_center/backends/protocols.py
  - src/control_center/routes/personal.py
  - src/control_center/page_sources.py
  - src/control_center/build.py
  - tests/control_center/test_vq3_search_notes.py
checks:
  - python -m pytest -q tests/control_center/test_vq3_search_notes.py tests/control_center/test_vault_routes.py tests/control_center/test_engine_search_contract.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/backends/protocols.py src/control_center/routes/personal.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_vq3_search_notes.py
  - ruff format --check src/control_center/backends/protocols.py src/control_center/routes/personal.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_vq3_search_notes.py
  - mypy --follow-imports=silent src/control_center/backends/protocols.py src/control_center/routes/personal.py src/control_center/page_sources.py src/control_center/build.py
  - pydoclint src/control_center/backends/protocols.py src/control_center/routes/personal.py src/control_center/page_sources.py src/control_center/build.py
---
# Brain: Search shows notes beside past chats

## Goal
`GET /search` answers only with past chats. Add the matching notes as a second section. The page already draws any section.

1. src/control_center/backends/protocols.py: add `search(self, query: str) -> NoteHits` to the `Vault` protocol, after `today`, with a one-line docstring and `...`.
2. src/control_center/routes/personal.py: `search` first takes `results = backends.engine.search(q)`. When `q.strip()` is empty, return it. Then call `backends.vault.search(q)`.
   - With hits: append `SearchSection(name="Notes", results=[...])`. Each `SearchResult` has `id` `f"{hit.cls}/{hit.rel}"`, the title, `meta` the snippet, and `href` `f"/notes/{hit.cls}/{quote(hit.rel)}"` (`urllib.parse.quote`, which keeps `/`).
   - No hits: append nothing.
   - `BackendError` of any kind (the service isn't answering, or is an older one that doesn't know the operation): append `SearchSection(name="Notes can't be searched right now", results=[])`, so an outage never looks like "nothing matched" and the past chats still show.
   Return `results.model_copy(update={"sections": [...]})`; do not change the engine's list. Move the work into a private function `_with_notes(results, backends, query)` that calls `backends.vault.search(query)` in those words, because page_sources.py reads the source to find it.
3. src/control_center/page_sources.py: `"vault.search": "searching notes",` in `SOURCE_LABELS`, after `vault.recent`.
4. src/control_center/build.py: the `/search` area's text says "Search across your past chats and notes, and the Guide."

## Tests
Create tests/control_center/test_vq3_search_notes.py. Use the app and client the way tests/control_center/test_vault_routes.py does, and replace `backends.vault` with a small fake where a test needs one.
- A word in a sample note gives a Notes section whose href opens: GET the same class and path under the note route answers 200.
- The chat section, when there is one, still comes first and is unchanged.
- A path with a space, `#` and `?` in it is quoted in the href, and `/` is not. Test only the href: the note route cuts a path at `#`.
- No matching note: no Notes section. An empty `q` and `q=%20`: the fake vault is never called.
- The fake raising `ConflictError("marker")`, and `RefusedError("marker")`: 200, the chat results are there, the section named "Notes can't be searched right now" is there with no results, and "marker" is nowhere in the answer.
- A snippet with `<b>` in it comes back as the same plain text.

## Read only these
- `grep -n 'class Vault(Protocol)' -A30 src/control_center/backends/protocols.py`
- `sed -n 1,58p src/control_center/routes/personal.py`
- `grep -n '/search' -A4 src/control_center/routes/personal.py`
- `grep -n 'class SearchResult(' -A28 src/control_center/contract/today.py`
- `grep -n '"vault\.' src/control_center/page_sources.py`
- `grep -n '"/search",$' -A9 src/control_center/build.py`
- `sed -n 1,60p tests/control_center/test_vault_routes.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py, or a constant or class docstring it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or the search words, in an error message or a log. A wrong answer here could show private notes: an independent reviewer reads every line.

## Done when
All checks pass.
