---
id: rfw6-pass-page-facts
kind: feature
risk: R1
priority: 45
steps: 50
minutes: 30
data_class: public
gates: [done:rfw3-engine-guide]
allowed_paths:
  - src/control_center/backends/protocols.py
  - src/control_center/backends/mock/engine_shell.py
  - src/control_center/routes/shell.py
  - tests/control_center/test_rfw6_pass_page_facts.py
checks:
  - python -m pytest -q tests/control_center/test_rfw6_pass_page_facts.py tests/control_center/test_guide_pages.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/backends/protocols.py src/control_center/backends/mock/engine_shell.py src/control_center/routes/shell.py tests/control_center/test_rfw6_pass_page_facts.py
  - ruff format --check src/control_center/backends/protocols.py src/control_center/backends/mock/engine_shell.py src/control_center/routes/shell.py tests/control_center/test_rfw6_pass_page_facts.py
  - mypy --follow-imports=silent src/control_center/backends/protocols.py src/control_center/backends/mock/engine_shell.py src/control_center/routes/shell.py
---
# Wayfinder: hand the page's facts to the answer

## Goal
`GET /guide/page` already works out what is true about a page. The question route must hand the
same facts to whoever answers. The server works them out; the browser never sends them.
1. In protocols.py, `guide_ask(self, question: GuideQuestion, facts: GuidePage | None = None) -> GuideAnswer`.
   Add one sentence to its docstring: `facts` is what is true about the page now.
2. The mock's `guide_ask` in engine_shell.py takes the same argument and ignores it (add `_ = facts`
   only if ruff asks). Its answers don't change. Add `facts` to its docstring's Args.
3. In routes/shell.py, move the two lines of `guide_page_facts` into a helper
   `_facts(request: Request, backends: Backends, path: str) -> GuidePage` and use it in both routes.
   `guide_ask` takes `request: Request` first and returns
   `backends.engine.guide_ask(body, _facts(request, backends, body.page))`.

## Tests
Create tests/control_center/test_rfw6_pass_page_facts.py:
- Replace `engine.guide_ask` on the mock backends with a function that records its arguments. A POST
  to `/api/v1/guide/ask` for page `/approvals` passes a `GuidePage` whose `name` is "Approvals".
- A request body with an extra `facts` key never reaches the recorded facts: they are still the
  server's own (accept a 422 as well).
- The same page gives equal facts from `GET /api/v1/guide/page?path=/approvals` and in the recorded call.
- Without the replacement, the mock still answers with 200.

## Read only these
- `sed -n 1,45p src/control_center/routes/shell.py`
- `sed -n 98,130p src/control_center/backends/mock/engine_shell.py`
- `grep -n 'guide_ask' -A4 src/control_center/backends/protocols.py`
- `grep -n 'GuideAnswer' src/control_center/backends/protocols.py src/control_center/backends/mock/engine_shell.py`
- `sed -n 1,75p tests/control_center/test_guide_pages.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
