---
id: uc4-journal-new-notes
kind: feature
risk: R2
priority: 9
steps: 60
minutes: 40
data_class: public
gates: [done:uc3-undo-change]
allowed_paths:
  - src/aiplatform/aivault/service.py
  - tests/aiplatform/test_uc4_journal_new_notes.py
checks:
  - python -m pytest -q tests/aiplatform/test_uc4_journal_new_notes.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/service.py tests/aiplatform/test_uc4_journal_new_notes.py
  - ruff format --check src/aiplatform/aivault/service.py tests/aiplatform/test_uc4_journal_new_notes.py
  - mypy --follow-imports=silent src/aiplatform/aivault/service.py
  - pydoclint src/aiplatform/aivault/service.py
---
# Vault service: record every new note

## Goal
Captures and drafts are written by the private function `_create` in src/aiplatform/aivault/service.py. Make it go through the change journal, so each can be undone.
1. `_create(root: Path, cls: DataClass, rel: str, text: str, actor: str = "owner") -> None`. First keep today's limits: `parts(rel, cls)` must give exactly two names, the first in `layout.WRITABLE`, the last ending in `.md`; otherwise `Refusal("refused", ...)` with the sentence `open_note` uses today.
2. Then `changes.commit(root, cls, (changes.Edit(rel, None, text),), actor=actor, kind=..., now=datetime.now(UTC))`, where the kind is `capture` for `captures`, `draft` for `drafts` and `note` for anything else.
3. `changes.ChangeConflictError` becomes `FileExistsError()` `from None`, because the callers pick another name on it. Another `changes.ChangeError` becomes `Refusal("refused", str(exc))`. `FileNotFoundError` stays "The folder does not exist yet.", and any other `OSError` becomes `Refusal("refused", "The Mac couldn't write the note. Try again.")`, both `from None`.
4. `job_draft` passes `actor="job"`. Change no other caller.
Import `changes` from `aiplatform.aivault`, and `layout` from `aiplatform.vault` if it isn't there: a name in capitals must not be imported by itself, because that changes the pin.

## Tests
Create tests/aiplatform/test_uc4_journal_new_notes.py. Use `from tests.aiplatform.test_aivault_service import BRAIN, TOOLS, vault  # noqa: F401`.
- A capture leaves one record: actor `owner`, kind `capture`, state `done`, the note's exact text as `after`. `changes.undo` removes the note.
- A draft from `TOOLS` leaves actor `job`, kind `draft`; a restricted draft's record has class restricted.
- A second draft with the same name: refused as today, one record.
- A capture whose first random name is taken (monkeypatch `secrets.token_hex` in the service module to give `aaaaaa`, then `bbbbbb`) is saved under the second.
- When the record can't be written (`_system/changes` is a file): `refused` with the journal's sentence, and no note exists.
- `changes.commit` raising `OSError("/Users/x/secret")`: the fixed sentence without `secret`.

## Read only these
- `sed -n '/^def _create/,/^def _add/p' src/aiplatform/aivault/service.py`
- `sed -n 26,47p src/aiplatform/aivault/service.py`
- `sed -n '/    def brain_capture(/,/    # --- jobs ---/p' src/aiplatform/aivault/service.py`
- `sed -n '/    def job_draft/,$p' src/aiplatform/aivault/service.py`
- `sed -n '/^def commit/,/^    Args:/p' src/aiplatform/aivault/changes.py`
- `sed -n '/^def open_note/,/^def _open_leaf/p' src/aiplatform/vault/layout.py`
- `sed -n 1,42p tests/aiplatform/test_aivault_service.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
