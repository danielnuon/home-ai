---
id: rfw7-guide-uses-facts
kind: feature
risk: R1
priority: 45
steps: 60
minutes: 40
data_class: public
gates: [done:rfw6-pass-page-facts]
allowed_paths:
  - src/control_center/backends/engine/guide.py
  - src/control_center/wiring.py
  - tests/control_center/test_rfw7_guide_uses_facts.py
checks:
  - python -m pytest -q tests/control_center/test_rfw7_guide_uses_facts.py tests/control_center/test_rfw3_engine_guide.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/backends/engine/guide.py src/control_center/wiring.py tests/control_center/test_rfw7_guide_uses_facts.py
  - ruff format --check src/control_center/backends/engine/guide.py src/control_center/wiring.py tests/control_center/test_rfw7_guide_uses_facts.py
  - mypy --follow-imports=silent src/control_center/backends/engine/guide.py src/control_center/wiring.py
  - pydoclint src/control_center/backends/engine/guide.py src/control_center/wiring.py
---
# Wayfinder: answer from the page's facts, in its own voice

## Goal
`guide_messages` already takes a `Panel(prompt, facts)`. `EngineGuide` must give it one.
1. In guide.py add `panel_facts(page: GuidePage) -> dict[str, str]` with exactly these keys:
   - `page`: `page.name`
   - `state`: "Built." for built; "Partly built. Still missing: {missing}" for partial ("Partly built."
     when `missing` is empty); "Not built yet." for not_built
   - `about`: `page.about`
   - `you_can`: the entries of `can` joined with a space, or "Nothing yet." when there are none and
     the page isn't built, or "Nothing listed." when there are none on another page
   - `needs_you`: `page.waits`, or "Brain keeps no count for this page." when it is None
2. `EngineGuide.__init__` takes a fourth argument `prompt: str = ""`, the panel's system prompt.
3. `guide_ask(self, question: GuideQuestion, facts: GuidePage | None = None)`: with `facts` and a
   non-empty `prompt`, pass `panel=Panel(prompt, panel_facts(facts))` to `guide_messages` and ask the
   model even when the search has no hits. Without either, everything stays as it is, the fixed
   no-hits answer included. Errors, length limits and sources don't change.
4. In wiring.py, pass `panel_prompt(personas.load(<release root>/personas/gov-6-wayfinder.md))`. When
   loading raises `PersonaError` or `OSError`, pass "" so the panel still answers the old way.

## Tests
Create tests/control_center/test_rfw7_guide_uses_facts.py, with a fake library and a fake ask that
records the messages:
- `panel_facts`: one case each for built, partial with and without `missing`, and not_built; `waits`
  None and set; `can` empty and with two entries.
- With facts and a prompt: the system message is the prompt, and the user message's JSON has
  `page_facts` equal to `panel_facts(...)`.
- No hits with facts: the model is asked, and the answer has no sources. No hits without facts: the
  fixed answer, and the model is not asked. No hits with facts but an empty prompt: the same.
- A blank question is still refused before anything is searched.

## Read only these
- `cat src/control_center/backends/engine/guide.py`
- `sed -n '/^class GuidePage/,/^class GuideSource/p' src/control_center/contract/shell.py`
- `sed -n '/^class Panel/,/^def labels/p' src/aiplatform/jobs/guide_ask.py`
- `grep -n 'EngineGuide' -B6 -A6 src/control_center/wiring.py`
- `sed -n 1,60p tests/control_center/test_rfw3_engine_guide.py`

## Boundaries
Only the listed paths. Never edit personas/, a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
