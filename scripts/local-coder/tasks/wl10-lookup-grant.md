---
id: wl10-lookup-grant
kind: feature
risk: R2
priority: 12
steps: 80
minutes: 50
data_class: public
gates: [done:wl9-lead-web, done:ad2-build-tool]
allowed_paths:
  - src/aiplatform/pipeline_engine/tools.py
  - src/aiplatform/tool_server/identity.py
  - src/aiplatform/tool_server/policy_engine.py
  - src/aiplatform/tool_server/server.py
  - config/policy.yaml
  - personas/po-1-atlas.md
  - tests/aiplatform/test_wl10_lookup_grant.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl10_lookup_grant.py tests/aiplatform/test_front_door.py tests/aiplatform/test_personas.py tests/aiplatform/test_persona_grants_matrix.py tests/aiplatform/test_isolation_egress.py tests/aiplatform/test_isolation_tool_server.py
  - ruff check src/aiplatform/pipeline_engine/tools.py src/aiplatform/tool_server/identity.py src/aiplatform/tool_server/policy_engine.py src/aiplatform/tool_server/server.py tests/aiplatform/test_wl10_lookup_grant.py
  - ruff format --check src/aiplatform/pipeline_engine/tools.py src/aiplatform/tool_server/identity.py src/aiplatform/tool_server/policy_engine.py src/aiplatform/tool_server/server.py tests/aiplatform/test_wl10_lookup_grant.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/tools.py src/aiplatform/tool_server/identity.py src/aiplatform/tool_server/policy_engine.py src/aiplatform/tool_server/server.py
  - pydoclint src/aiplatform/pipeline_engine/tools.py src/aiplatform/tool_server/identity.py src/aiplatform/tool_server/policy_engine.py src/aiplatform/tool_server/server.py
---
# Only Atlas may look things up on the web

## Goal
Add the tool name `web.lookup` to the platform's rules. Another task registers its handler.
1. config/policy.yaml: `"web.lookup"` after `"web.research"` in `ceiling.tools`; in `network_profiles`, after `"docs"`: `"lookup": ["api.open-meteo.com", "geocoding-api.open-meteo.com", "api.tavily.com"]`.
2. identity.py: `P01` gains `"web.lookup"` beside `"calendar.invite"`. No other profile, and no profile's network set gains `lookup`.
3. policy_engine.py: `web.lookup` joins `web.research` and `browser.task` in the check that calls `_web_refusal`.
4. server.py: `tools_for` offers `web.lookup` only when it is in `self.handlers`, as `notes.*` already is (without the condition on `who.tools`). In `call`, `web.lookup` gets the same empty `args_masked` as `notes.*`; its reason stays the real one.
5. tools.py: `web.lookup` in `LEAD_TOOLS`, and a line in the set's docstring that it is the only web tool and takes no arguments. In `TOOL_SCHEMAS`: `"web.lookup": _schema("Look up something public or current on the web for the Owner's last message: weather, news, opening hours, prices, scores, facts. It can also read a page the Owner gives a link to. Use it whenever the answer may have changed or you are not sure. It takes no arguments: it reads the Owner's own words. Once per message.")`. If tools.py has a set named `OUTSIDE_TOOLS`, add `web.lookup` to it.
6. `identity_for` in tools.py gets a last parameter `turn: str = ""` (document it), and `extra` gets `"turn": turn`.
7. personas/po-1-atlas.md: `web.lookup` at the end of the `grants` list. Change nothing else in that file.

## Tests
Create tests/aiplatform/test_wl10_lookup_grant.py.
- With a made-up handler registered, Atlas is offered `web.lookup`; spark, foreman, custodian and wayfinder are not. Without a handler nobody is.
- The policy engine denies it for a restricted workspace, for `seen_restricted`, and for every profile but P01.
- The `lookup` network profile holds exactly the three hosts; `host_allowed` refuses `example.com`, `evil-api.tavily.com` and `api.tavily.com.evil.example` for it; no profile in `PROFILES` has it in `network`.
- `ToolServer.call(..., "web.lookup", {"query": "SECRET"})`: "SECRET" is not in the audit events.
- `identity_for(..., turn="T1").extra["turn"] == "T1"`.
- `load("personas/po-1-atlas.md")` works and grants it.

## Read only these
- `sed -n 1,75p src/aiplatform/pipeline_engine/tools.py`
- `sed -n '/^def identity_for/,/^class PlatformTools/p' src/aiplatform/pipeline_engine/tools.py`
- `grep -n '"P01"' -B2 -A2 src/aiplatform/tool_server/identity.py`
- `sed -n '/    def decide/,/    def _tool_refusal/p' src/aiplatform/tool_server/policy_engine.py`
- `sed -n '/    def tools_for/,/        handler = self.handlers/p' src/aiplatform/tool_server/server.py`
- `head -12 personas/po-1-atlas.md`
- `sed -n 1,45p config/policy.yaml`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
