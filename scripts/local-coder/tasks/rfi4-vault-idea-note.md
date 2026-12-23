---
id: rfi4-vault-idea-note
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/aivault/service.py
  - src/control_center/backends/vault_client.py
  - tests/aiplatform/test_rfi4_vault_idea_note.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfi4_vault_idea_note.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/service.py src/control_center/backends/vault_client.py tests/aiplatform/test_rfi4_vault_idea_note.py
  - ruff format --check src/aiplatform/aivault/service.py src/control_center/backends/vault_client.py tests/aiplatform/test_rfi4_vault_idea_note.py
  - mypy --follow-imports=silent src/aiplatform/aivault/service.py src/control_center/backends/vault_client.py
  - pydoclint src/aiplatform/aivault/service.py src/control_center/backends/vault_client.py
---
# Vault service: Brain saves a framed idea

## Goal
In src/aiplatform/aivault/service.py add the op `brain.idea`, for Brain's user ID only, as `VaultService.brain_idea(self, request: Json) -> Json`. `IDEA_NAME`, `IDEA_VERSIONS`, `IDEAS_PER_DAY` and the `AUDITED` entry are already there; change no constant, signature or existing docstring.
- `name` is read with `_text(request, "name", 90)` and must fully match `IDEA_NAME`, else `Refusal("bad_request", "That is not an idea note's name.")`. `text` is read with `_text(request, "text", DRAFT_MAX)`. A text that does not start with `"---\ntype: idea\n"` is refused as `bad_request`, "That is not an idea note.", so Brain cannot write another kind of note here.
- The class is always internal: a `cls` in the request is ignored, never read.
- Write with `_create` to `drafts/<name>`. The vault never replaces a note, and the Owner may frame an idea again, so when the name is taken try `<stem>-2.md`, `<stem>-3.md` up to `<stem>-<IDEA_VERSIONS>.md`. When all are taken raise `Refusal("refused", "This idea has too many saved versions.")`.
- When `drafts/` of the internal class already holds `IDEAS_PER_DAY` files whose names start with `idea-` and that were last modified today (UTC, from `self.today()`), raise `Refusal("refused", f"{IDEAS_PER_DAY} idea notes today is the limit.")`. Count with `os.scandir` and `follow_symlinks=False`; a folder that cannot be read counts as 0.
- Hold `self._capture_lock` for the whole search and write. Return `{"rel": rel, "cls": "internal"}`.
Add the op to the Brain table in `handle`. No other caller gets it.
In src/control_center/backends/vault_client.py add `AivaultVault.save_idea(self, name: str, text: str) -> str`, which asks `brain.idea` and returns the `rel` string.

## Tests
Create tests/aiplatform/test_rfi4_vault_idea_note.py:
Build the service and a temporary vault as tests/aiplatform/test_aivault_service.py does.
- A first save writes internal/drafts/<name> with the exact text. Other text gives `-2`, then `-3`; the earlier files keep their bytes.
- With IDEA_VERSIONS notes taken, different text is refused.
- "x.md", "../idea-20260101-000000-abcdef.md", "idea-20260101-000000-abcdef.md\n", the same name with Arabic-Indic digits (U+0660 to U+0669) in the date, a blank text and a note with `type: note` are refused.
- With the daily limit reached (monkeypatch it to 2) a third note is refused; notes modified yesterday do not count.
- A note made by `note_text` in aiplatform.jobs.idea_sessions for a made-up session is accepted and `parse_note` reads the saved file with type `idea`; a note that does not parse would be saved but never listed.
- `cls: "restricted"` in the request still writes to internal.
- The tools, jobs and an unknown user ID get "forbidden".
- The audit gets one line per call with the name as path and never the text.
- `save_idea` sends the right op and fields and returns the rel (monkeypatch `call` in vault_client); a refusal raises the mapped error.

## Read only these
- `sed -n '/^def note_text/,/^def /p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/^IDEA_NAME/,/^_CONTROL/p;/^def _text/,/^def _add/p' src/aiplatform/aivault/service.py`
- `sed -n '/    def handle(/,/    # --- Brain/p' src/aiplatform/aivault/service.py`
- `sed -n '/    def job_draft/,$p' src/aiplatform/aivault/service.py`
- `sed -n 25,85p src/control_center/backends/vault_client.py`
- `sed -n 1,75p tests/aiplatform/test_aivault_service.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
