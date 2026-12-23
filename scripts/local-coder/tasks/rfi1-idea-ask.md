---
id: rfi1-idea-ask
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/jobs/idea_ask.py
  - src/aiplatform/pipeline_engine/local.py
  - tests/aiplatform/test_rfi1_idea_ask.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfi1_idea_ask.py
  - ruff check src/aiplatform/jobs/idea_ask.py src/aiplatform/pipeline_engine/local.py tests/aiplatform/test_rfi1_idea_ask.py
  - ruff format --check src/aiplatform/jobs/idea_ask.py src/aiplatform/pipeline_engine/local.py tests/aiplatform/test_rfi1_idea_ask.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_ask.py src/aiplatform/pipeline_engine/local.py
  - pydoclint src/aiplatform/jobs/idea_ask.py src/aiplatform/pipeline_engine/local.py
---
# Idea chat: ask the resident model through the router

## Goal
Create src/aiplatform/jobs/idea_ask.py with `ROLE = "Spark"`, `class ModelStopped(RuntimeError)` and `router_ask(router: Router, role: str = ROLE) -> Callable[[list[dict[str, str]]], str]`. The returned function is the `Ask` that `aiplatform.jobs.idea_sessions` takes. For one list of messages it:
- calls `router.route(Request(role=role, prompt_tokens=<characters of all contents // 4 + 1>, priority=Priority.INTERACTIVE), Payload(messages=tuple(messages), on_token=sink))`. It passes no `cloud` argument: the default context keeps every call on this Mac.
- gathers the answer in `sink(token, attempt)`: a new attempt number clears what was gathered, and tokens with `token.reasoning` are skipped. Use a lock, as `_Collector` does.
- returns the gathered text stripped. When the last record's `stop_reason` is not "finished", or the text is empty, raise `ModelStopped` with the stop reason. It must not be a `ValueError`: the caller reads `ValueError` as an unreadable reply.
The router refuses a role that is not in its table, and today only the leads are. In src/aiplatform/pipeline_engine/local.py add `HELPER_ROLES = {"Spark": Family.CONVERSE, "Custodian": Family.CONVERSE, "Wayfinder": Family.CONVERSE}` with a docstring (the idea planner, the maintenance triage and the guide, all on the resident model), and give the `Router` in `build_local` `LEAD_ROLES | HELPER_ROLES`. Import `Family` from aiplatform.inference.families.
Errors from the router propagate. Keep no state between calls and log no message text.

## Tests
Create tests/aiplatform/test_rfi1_idea_ask.py:
Use a small fake router whose `route(request, payload)` sends scripted `Token` values to `payload.on_token` and returns `CallRecord` values.
- Tokens "1. " and "Who?" give "1. Who?"; a reasoning token is left out.
- Attempt 0 sends "bad", attempt 1 sends "good": the result is "good".
- The request has role "Spark", INTERACTIVE priority, the expected token estimate, and `cloud == CloudContext()`; the messages arrive unchanged.
- An empty answer and a "cancelled" record raise ModelStopped, and `not issubclass(ModelStopped, ValueError)`.
- With the real table: `Router(<any object>, <an in-memory Ledger>, LEAD_ROLES | HELPER_ROLES).family_of` answers for "Spark", "Custodian" and "Wayfinder", and still raises PermissionError for "Nobody". No helper name is also a lead's name with another family.
- Patch `Router`, `RemoteWorker`, `lockfile.load` and `assemble` in local.py, call `build_local`, and check that the router got both tables.
- A `Deferred` raised by the router propagates. Two calls in a row do not mix text.

## Read only these
- `sed -n '/^class Request/,/^class Refus/p' src/aiplatform/inference/router.py | head -40`
- `sed -n '/^class _Collector/,/^    def show/p' src/aiplatform/pipeline_engine/engine_model.py`
- `grep -n '^class Token' -A14 src/aiplatform/inference/engine.py`
- `sed -n 1,85p src/aiplatform/pipeline_engine/local.py`
- `sed -n '/^class CallRecord/,/pool_mode/p' src/aiplatform/inference/ledger.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
