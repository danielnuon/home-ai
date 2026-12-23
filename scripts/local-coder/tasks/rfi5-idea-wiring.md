---
id: rfi5-idea-wiring
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 45
data_class: public
gates: [done:ia1-session-ideas, done:ob3-brain-outbox, done:rfi1-idea-ask, done:rfi4-vault-idea-note]
allowed_paths:
  - src/control_center/backends/live_ideas.py
  - src/control_center/wiring.py
  - docs/STATUS.md
  - tests/control_center/test_rfi5_idea_wiring.py
checks:
  - python -m pytest -q tests/control_center/test_rfi5_idea_wiring.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/backends/live_ideas.py src/control_center/wiring.py tests/control_center/test_rfi5_idea_wiring.py
  - ruff format --check src/control_center/backends/live_ideas.py src/control_center/wiring.py tests/control_center/test_rfi5_idea_wiring.py
  - mypy --follow-imports=silent src/control_center/backends/live_ideas.py src/control_center/wiring.py
  - pydoclint src/control_center/backends/live_ideas.py src/control_center/wiring.py
---
# Idea chat: run it on the local model in the installed Brain

## Goal
1. Create src/control_center/backends/live_ideas.py with `live_ideas(router: Router, vault: AivaultVault, data_dir: Path, request: Callable[[str, str], str]) -> SessionIdeas`. It builds `IdeaSessions(data_dir / "ideas", <the wrapped router_ask(router)>, vault.save_idea, request, now)` with `now` giving the current UTC time, and wraps it in `SessionIdeas`.
2. The planner can stop without an answer. Wrap the `router_ask` function so that `ModelStopped`, `Deferred`, `EngineUnavailable`, `EngineFailed`, `NotLoaded` and `SwitchRefused` become `ConflictError("The local model didn't finish. Try again.")`, and `ContextTooLong` becomes `ConflictError("This idea chat is too long for the local model. Frame it or start a new one.")`. `ContextTooLong` is a `ValueError`, so without this `SessionIdeas` would call it an unreadable reply. Brain's outbox already raises Brain's own errors; do not wrap it.
3. In src/control_center/wiring.py use `live_ideas(local.router, vault, <the engine data folder>, Outbox().request)` (`Outbox` from control_center/backends/outbox.py) when `engine == "local"` and `live`, with the same `AivaultVault` the `vault` field gets. Every other composition keeps `MockIdeas()`. Replace the comment on that line.
4. In docs/STATUS.md, in the Phase 2 row of the table, add one sentence: the idea chat runs on the local model behind `/api/v1/idea-chats`; its page waits for the Owner's design review.
No page changes here. The page-state test runs the stand-in engine, so its `EXPECTED` table stays as it is. Leave the idea chat's page entry in build.py uncleared; that waits for the page.

## Tests
Create tests/control_center/test_rfi5_idea_wiring.py:
Use a fake router (as in tests/aiplatform/test_rfi1_idea_ask.py), a fake vault object with `save_idea`, a fake `request` and a `tmp_path` data folder.
- start, answer "frame it" and confirm run through to "confirmed": the note went to save_idea, and `request` got the idea's id and text.
- A router raising EngineUnavailable gives ConflictError on start and stores no session.
- `ContextTooLong` gives its own ConflictError and `SwitchRefused` the general one.
- A ConflictError from `request` passes through confirm unchanged, and the idea stays "framed".
- `build_mock_backends()` still has MockIdeas.

## Read only these
- `sed -n 84,125p src/control_center/wiring.py`
- `sed -n '/^class IdeaSessions/,/    def get/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/^class SessionIdeas/,/    def start/p' src/control_center/backends/ideas.py`
- `grep -n '^class \|    def ' -A4 src/control_center/backends/outbox.py`
- `grep -n '^class' -A3 src/aiplatform/inference/worker.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
