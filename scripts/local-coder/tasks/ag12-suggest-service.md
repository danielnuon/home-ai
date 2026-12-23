---
id: ag12-suggest-service
kind: feature
risk: R2
priority: 70
steps: 110
minutes: 60
data_class: public
gates: [done:ag11-desk-did, done:ag7-gate-vault-apply, done:uc8-show-change-op]
allowed_paths:
  - src/aiplatform/aivault/service.py
  - src/aiplatform/aivault/__main__.py
  - tests/aiplatform/test_ag12_suggest_service.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag12_suggest_service.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/service.py src/aiplatform/aivault/__main__.py tests/aiplatform/test_ag12_suggest_service.py
  - ruff format --check src/aiplatform/aivault/service.py src/aiplatform/aivault/__main__.py tests/aiplatform/test_ag12_suggest_service.py
  - mypy --follow-imports=silent src/aiplatform/aivault/service.py src/aiplatform/aivault/__main__.py
  - pydoclint src/aiplatform/aivault/service.py src/aiplatform/aivault/__main__.py
---
# Vault service: answer the suggestion operations

## Goal
src/aiplatform/aivault/suggest_desk.py is written; connect it.
1. src/aiplatform/aivault/service.py: `VaultService` gets a field `approvals: suggest_desk.Approvals | None = None` ("The approval gate for Atlas's changes; None means nothing can be approved.") after `killed`, and `__post_init__` makes `self.desk = suggest_desk.SuggestDesk(root=self.root, areas=AREAS, approvals=self.approvals, find=self._find, killed=lambda: self.killed(), now=lambda: datetime.now(UTC), audit=lambda event: self.audit(event))` (a field `desk` with `init=False`).
2. `_find(self, watch: str, skip: ...) -> list[candidates.Candidate]`: for each class of `suggest_desk.CLASSES`, `candidates.find` with `self.index(cls)` while holding `self._locks[cls]`, `today=self.today()`, `now=time.time()` and `watch=candidates.watch_terms(watch)`; then `candidates.pick` with `turn = today.toordinal() * 3 + slot`, where `slot` is 0 before 12:00 local time, 1 before 17:00 and 2 after.
3. In `handle`'s table: for Brain `brain.suggestions` (`desk.listing`), `brain.approve_suggestion`, `brain.dismiss_suggestion`, `brain.pause_atlas` and `brain.atlas_did` (`desk.did`). For `jobs_uid`, beside the job ops, `job.candidates` and `job.suggest` (`desk.candidates`, `desk.offer`), which are `SUGGEST_OPS`. The tool server gets none of them, and neither does a `jobs_uid` that is Brain's or the tool server's.
4. A `suggestions.SuggestionError` from any of them becomes `Refusal("refused", str(exc))`, `from None`, in one private wrapper.
5. `_audit`: add `"suggestion"` to the end of the keys whose value becomes the path. `AUDITED` already names the operations.
6. `brain_forget`: after `changes.forget`, call `self.desk.forget_change(<the change's action>)`; its error becomes the same refusal.
7. src/aiplatform/aivault/__main__.py: a class `GateApprovals` with `gate: GateClient`: `request` is `gate.call("request_approval", action=action)["id"]`, `collect` is `gate.call("collect", id=approval)["token"]`, `redeem` is `gate.call("redeem", id=approval, token=token, action=action)`. A `ValueError`, `KeyError` or `TypeError` (a garbled answer) becomes `GateRefusedError("unreachable", "The approval gate is not answering.")`. `main` passes `approvals=GateApprovals(gate)`. `index_forever` calls `service.desk.apply_due()` after `refresh()`, in a `try` of its own that logs `applying suggestions failed` with the type of the error only: a failed index pass must not stop it, nor the other way round.

## Tests
Create tests/aiplatform/test_ag12_suggest_service.py. Use `from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, vault  # noqa: F401`.
- End to end with a fake `approvals`: a `jobs_uid` gets candidates and offers one, Brain lists it, approves it, `desk.apply_due()` changes the note, `brain.atlas_did` shows it, `brain.undo` puts it back.
- Each operation from every other caller is `forbidden`; `TOOLS` and `BRAIN` can't offer, and a `jobs_uid` can't approve, dismiss, pause or list.
- A desk refusal comes back as `refused` with its sentence.
- Offer, approve, dismiss and pause leave one audit line each, with the suggestion's id where there is one and no title, `why` or text; listing leaves none.
- `brain.forget` of an Atlas change removes its suggestion record too.
- A restricted note is never a candidate and an offer for one stores nothing.
- `GateApprovals` with a fake client: the three calls, and a garbled answer.
- `index_forever` with `refresh` raising still applies, and with `apply_due` raising still goes on; the log has no text of the error.

## Read only these
- `sed -n '/^class VaultService/,/    # --- indexing/p' src/aiplatform/aivault/service.py`
- `sed -n '/    def handle(/,/    # --- Brain ---/p' src/aiplatform/aivault/service.py`
- `grep -n 'def brain_forget' -A25 src/aiplatform/aivault/service.py`
- `sed -n '/^def index_forever/,/^def gate_redeemer/p' src/aiplatform/aivault/__main__.py`
- `sed -n '/^def main/,$p' src/aiplatform/aivault/__main__.py`
- `grep -n '    def \|^def ' src/aiplatform/aivault/suggest_desk.py`
- `sed -n '/^def find/,/^    """/p' src/aiplatform/aivault/candidates.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
