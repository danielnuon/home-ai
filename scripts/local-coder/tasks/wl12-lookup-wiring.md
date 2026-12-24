---
id: wl12-lookup-wiring
kind: feature
risk: R2
priority: 12
steps: 70
minutes: 45
data_class: public
depends_on: [wl11-loop-lookup]
allowed_paths:
  - src/aiplatform/pipeline_engine/standin.py
  - src/aiplatform/pipeline_engine/local.py
  - src/control_center/wiring.py
  - tests/aiplatform/test_wl12_lookup_wiring.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl12_lookup_wiring.py tests/aiplatform/test_front_door.py tests/control_center/test_engine_chat.py
  - ruff check src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py src/control_center/wiring.py tests/aiplatform/test_wl12_lookup_wiring.py
  - ruff format --check src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py src/control_center/wiring.py tests/aiplatform/test_wl12_lookup_wiring.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py src/control_center/wiring.py
  - pydoclint src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py src/control_center/wiring.py
---
# Chat on the Mac asks the lookup daemon

## Goal
1. standin.py: a last field on `StandInOptions`, `web: Callable[[WorkStore], LeadWeb] | None = None`, with a docstring under it: "Makes the web lookup tool; None offers none." In `assemble`, after `PlatformTools(store, status).register(tools)`: when it is set, `tools.handlers.update(opts.web(store).handlers())`.
2. local.py: `LEAD_ROLES` passed to the router becomes `LEAD_ROLES | {WRITER_ROLE: Family.EXTRACT, READER_ROLE: Family.EXTRACT}`. A new last field on `LocalOptions`, `web_socket: Path = SOCKET` (from `web_lookup.service`), listed under `Attributes:` as "The web lookup daemon's socket." `build_local` passes `web=` a function that returns `LeadWeb(store, Rounds(router_ask(router, WRITER_ROLE), router_ask(router, READER_ROLE), <call>), date.today)`, where `<call>` is `lambda request: ipc.call(opts.web_socket, request, timeout=TIMEOUT_S)`.
3. wiring.py: the note under a reply ends at "on this Mac": `f"{label} · on this Mac"`. "nothing sent" is no longer always true; the reply itself says what was looked up.

## Tests
Create tests/aiplatform/test_wl12_lookup_wiring.py.
- `build_standin` with `web` set to a function that returns a `LeadWeb` on fakes: Atlas is offered the tool, spark is not. Without it, nobody is.
- A whole turn on the stand-in, with a scripted model that calls `web.lookup` and fakes for the writer, the reader and the daemon: the reply ends with the sources.
- With a real `JsonLineServer` on a socket in tmp_path that answers like the daemon, and `Rounds.call` made as in step 2: the request arrives and the answer comes back.
- `inspect.getsource(wiring)` doesn't hold "nothing sent".

## Read only these
- `sed -n '/^class StandInOptions/,/^LEAD_ROLES/p' src/aiplatform/pipeline_engine/standin.py`
- `sed -n '/^def assemble/,/^    loop = /p' src/aiplatform/pipeline_engine/standin.py`
- `sed -n 10,87p src/aiplatform/pipeline_engine/local.py`
- `sed -n '/^class LeadWeb/,/    def lookup/p' src/aiplatform/pipeline_engine/lead_web.py`
- `sed -n '/^def router_ask/,/^    def ask/p' src/aiplatform/jobs/idea_ask.py`
- `grep -n "nothing sent" src/control_center/wiring.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
