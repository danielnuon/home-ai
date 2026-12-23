---
id: rfw4-platform-facts
kind: feature
risk: R1
priority: 63
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/pipeline_engine/tools.py
  - tests/aiplatform/test_rfw4_platform_facts.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfw4_platform_facts.py
  - ruff check src/aiplatform/pipeline_engine/tools.py tests/aiplatform/test_rfw4_platform_facts.py
  - ruff format --check src/aiplatform/pipeline_engine/tools.py tests/aiplatform/test_rfw4_platform_facts.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/tools.py
  - pydoclint src/aiplatform/pipeline_engine/tools.py
---
# Wayfinder: say what is true about the platform

## Goal
`PLATFORM_FACTS` in src/aiplatform/pipeline_engine/tools.py is old test data. It still says Discord is kept, but Discord was dropped for good on 2026-12-18.
- Replace the dictionary with these keys and one or two plain sentences each: `pool` (keep today's text), `cloud` (keep), `front_end` "Brain is the only front end, on the phone and at the desk.", `approvals` "Writes and outside actions wait for the Owner's approval in Brain; irreversible ones need a passkey.", `jobs` "Coding jobs run one or two at a time on the local model in a container without a network, and show on the Jobs page.", `updates` "The Owner installs new versions from the Updates page with a passkey.", `status` "What is built and what comes next is on the System build page.".
- Update the docstring under it: fixed facts for `platform.describe`; live values come from `platform.status`.
- `_describe` matches a key when the key, with "_" read as a space, is in the topic, or the topic has at least 3 characters and is in the key; no match still returns every fact.
Nothing else in the file changes.

## Tests
Create tests/aiplatform/test_rfw4_platform_facts.py:
- No fact mentions Discord, a phase number or a price other than $0.
- The topics "pool", "front end", "front" and "" return the documented facts; an unknown topic and the one-letter topic "o" return all of them.
- The result is still `{"facts": [...]}` of strings.

## Read only these
- `sed -n '/^PLATFORM_FACTS/,/^def identity_for/p;/    def _describe/,/    def _status/p' src/aiplatform/pipeline_engine/tools.py`
- `grep -rn 'platform.describe\|PLATFORM_FACTS\|Discord is kept' tests/aiplatform | head`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
