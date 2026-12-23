---
id: rfv6-speech-routes
kind: feature
risk: R1
priority: 66
steps: 70
minutes: 45
data_class: public
gates: [done:rfv4-speech-contract]
allowed_paths:
  - src/control_center/routes/speech.py
  - src/control_center/app.py
  - src/control_center/page_sources.py
  - src/control_center/build.py
  - tests/control_center/test_page_sources.py
  - tests/control_center/test_rfv6_speech_routes.py
checks:
  - python -m pytest -q tests/control_center/test_rfv6_speech_routes.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/routes/speech.py src/control_center/app.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_page_sources.py tests/control_center/test_rfv6_speech_routes.py
  - ruff format --check src/control_center/routes/speech.py src/control_center/app.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_page_sources.py tests/control_center/test_rfv6_speech_routes.py
  - mypy --follow-imports=silent src/control_center/routes/speech.py src/control_center/app.py src/control_center/page_sources.py src/control_center/build.py
  - pydoclint src/control_center/routes/speech.py src/control_center/app.py src/control_center/page_sources.py src/control_center/build.py
---
# Voice: Brain's speech routes

## Goal
Serve the speech contract. No page uses it yet: the buttons wait for the Owner's design review.
1. Create src/control_center/routes/speech.py: `POST /speech/transcribe` and `POST /speech/speak`, in the form of routes/ideas.py. Include the module in src/control_center/app.py after `ideas`.
2. A refused body must not come back. FastAPI's own 422 answer repeats the input, which here is the Owner's voice or words. In src/control_center/app.py add a handler for `fastapi.exceptions.RequestValidationError`, beside the two that are there. It answers 422 with `{"detail": [...]}` where each entry keeps only `type`, `loc` and `msg`, for every route, and logs nothing.
3. src/control_center/page_sources.py: "speech" in `ROUTE_MODULES` and labels `speech.speak` "reading replies aloud" and `speech.transcribe` "dictation".
4. src/control_center/build.py: add an area after `/voice`: path "/speech", name "Dictation and read-aloud", phase "Arrives with stage V1, voice with Atlas (spec v2 14)", description "Speak to Atlas and hear replies, on this Mac only.", paths `("/speech",)` and `to_come="The microphone and read-aloud buttons in Chat, and dictation through the Mac bridge."`. The installed Brain then refuses both routes while they are on the mock. Add `"/speech": "not_built"` to `EXPECTED` in tests/control_center/test_page_sources.py.
The web types come from the API through Node, which your sandbox does not have: the reviewer regenerates `schema.d.ts`.

## Tests
Create tests/control_center/test_rfv6_speech_routes.py:
Use the `client` fixture of tests/control_center/conftest.py.
- Both routes answer 200 with the mock's values.
- An empty body field and an over-long one give 422. The answer to an over-long text that holds "zebra-word" does not hold it, has no `input` key, and `caplog` does not hold it either.
- On the installed composition (the `installed` fixture's call in tests/control_center/test_page_sources.py) `build.derive(...).refusal("POST", "/speech/speak")` is not None, and `/voice` and `/speech` are "not_built".

## Read only these
- `cat src/control_center/routes/ideas.py`
- `sed -n 24,44p src/control_center/app.py`
- `sed -n 120,156p src/control_center/app.py`
- `grep -n 'ROUTE_MODULES' -A20 src/control_center/page_sources.py`
- `grep -n '"/voice",' -A6 src/control_center/build.py`
- `cat src/control_center/contract/speech.py`
- `grep -rn '422' tests/control_center | head`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
