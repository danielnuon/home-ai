---
id: vq1-search-op
kind: feature
risk: R2
priority: 8
steps: 70
minutes: 45
data_class: public
depends_on: [nl3b-recent-route]
allowed_paths:
  - src/aiplatform/vault/index.py
  - src/aiplatform/aivault/service.py
  - tests/aiplatform/test_vq1_search_op.py
checks:
  - python -m pytest -q tests/aiplatform/test_vq1_search_op.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_vault_index_search.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/index.py src/aiplatform/aivault/service.py tests/aiplatform/test_vq1_search_op.py
  - ruff format --check src/aiplatform/vault/index.py src/aiplatform/aivault/service.py tests/aiplatform/test_vq1_search_op.py
  - mypy --follow-imports=silent src/aiplatform/vault/index.py src/aiplatform/aivault/service.py
  - pydoclint src/aiplatform/vault/index.py src/aiplatform/aivault/service.py
---
# Vault service: brain.search

## Goal
Brain's Search finds past chats but not notes. Add the operation `brain.search` to src/aiplatform/aivault/service.py.

1. A method `brain_search(self, request: Json) -> Json` on `VaultService`, next to `brain_today`. `query = _text(request, "query", QUERY_MAX)`. There is no class or limit in the request: any other field is ignored.
2. In src/aiplatform/vault/index.py give `Index.search` a third parameter `hidden_areas: Sequence[str] = ()` and document it. With areas given, the SQL itself leaves out a hit whose row in `notes` has one of them, and a hit with no row there: join `notes` on `rel`, before `LIMIT`, with one `?` per area. A note without an area (NULL) stays in. Filtering after the limit would be a bug: many hidden notes would push out the allowed ones. With no areas given, the SQL and the answer stay as they are.
3. For each class in `BRAIN_CLASSES`, in that order, take `self.index(cls)` and, under `self._locks[cls]`, `index.search(query, 20, _HIDDEN_AREAS)`.
4. Each hit is `{"rel", "cls", "title", "snippet"}`, with `cls.name.lower()` as the class. Return `{"hits": [...]}`: public hits, then internal, each in the index's order.
5. Add it to the Brain part of the table in `handle`, and nowhere else. Do not add it to `AUDITED`: Brain's reads are not logged.

## Tests
Create tests/aiplatform/test_vq1_search_op.py. Import the fixture and names: `from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, _note, vault  # noqa: F401`.
- Put the made-up word "zebrafish" in the title of a note in each class folder and call `vault.refresh()`. The answer has the public and the internal note, in that order, and nothing from restricted. Asking with `"cls": "restricted"` and a `proof` gives the same answer.
- The word in an `internal/` note with `area: health`: not in the answer. With an unknown area, and with no area: in the answer.
- 25 matching notes in `internal/` give 20 hits. With 60 notes in `area: health` that have the word in the title and many times in the body, beside 3 allowed ones that have it once in a long body: exactly the 3 allowed ones.
- `Index.search(query, 20)` still finds a note with `area: health`: jobs see what they saw before.
- `""`, `"   "` and `'"*('` give no hits and no error. A number, a missing query and 201 characters are refused.
- `TOOLS`, `OTHER` and a `jobs_uid` get `forbidden`. Nothing is sent to `vault.audit`.

## Read only these
- `sed -n '/^class Hit/,/^class Index/p' src/aiplatform/vault/index.py`
- `sed -n '/    def search/,$p' src/aiplatform/vault/index.py`
- `sed -n '/^CREATE TABLE IF NOT EXISTS notes/,/fts5/p' src/aiplatform/vault/index.py`
- `grep -n 'def handle' -A32 src/aiplatform/aivault/service.py`
- `grep -n 'def brain_today' -A14 src/aiplatform/aivault/service.py`
- `grep -n 'def job_search' -A12 src/aiplatform/aivault/service.py`
- `sed -n 1,42p tests/aiplatform/test_aivault_service.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py, or a constant or class docstring it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or the search words, in an error message or a log. A wrong answer here could show private notes: an independent reviewer reads every line.

## Done when
All checks pass.
