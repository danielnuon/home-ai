---
id: rfv4-speech-contract
kind: feature
risk: R1
priority: 66
steps: 85
minutes: 55
data_class: public
gates: [done:rfv1-wav-check]
allowed_paths:
  - src/control_center/contract/speech.py
  - src/control_center/backends/protocols.py
  - src/control_center/backends/mock/speech.py
  - src/control_center/routes/speech.py
  - src/control_center/app.py
  - src/control_center/wiring.py
  - src/control_center/page_sources.py
  - src/control_center/build.py
  - tests/control_center/test_page_sources.py
  - tests/control_center/test_rfv4_speech_contract.py
checks:
  - python -m pytest -q tests/control_center/test_rfv4_speech_contract.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/contract/speech.py src/control_center/backends/protocols.py src/control_center/backends/mock/speech.py src/control_center/routes/speech.py src/control_center/app.py src/control_center/wiring.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_page_sources.py tests/control_center/test_rfv4_speech_contract.py
  - ruff format --check src/control_center/contract/speech.py src/control_center/backends/protocols.py src/control_center/backends/mock/speech.py src/control_center/routes/speech.py src/control_center/app.py src/control_center/wiring.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_page_sources.py tests/control_center/test_rfv4_speech_contract.py
  - mypy --follow-imports=silent src/control_center/contract/speech.py src/control_center/backends/protocols.py src/control_center/backends/mock/speech.py src/control_center/routes/speech.py src/control_center/app.py src/control_center/wiring.py src/control_center/page_sources.py src/control_center/build.py
  - pydoclint src/control_center/contract/speech.py src/control_center/backends/protocols.py src/control_center/backends/mock/speech.py src/control_center/routes/speech.py src/control_center/app.py src/control_center/wiring.py src/control_center/page_sources.py src/control_center/build.py
---
# Voice: Brain's speech routes on a mock

## Goal
Add dictation and read-aloud to Brain's API. No page uses them yet: the buttons wait for the Owner's design review. This has nothing to do with the old voice profiles under `/voice`; leave those alone.
1. Create src/control_center/contract/speech.py: `MAX_AUDIO_BASE64 = 16_000_000`; `Dictation(ContractModel)` with `audio_base64: str` (1 to MAX_AUDIO_BASE64 characters); `Transcript(ContractModel)` with `text: str`; `SpeakRequest(ContractModel)` with `text: str` (1 to 20,000 characters); `SpokenReply(ContractModel)` with `clips: list[str]` (base64 WAV, in order). Each class and the module get a docstring.
2. src/control_center/backends/protocols.py: `class Speech(Protocol)` with `transcribe(self, body: Dictation) -> Transcript` ("Text for the message box; the Owner edits and sends it. It is never sent or taken as an approval by itself.") and `speak(self, body: SpeakRequest) -> SpokenReply`. Add `speech: Speech` as the last field of `Backends`.
3. Create src/control_center/backends/mock/speech.py: `MockSpeech` answers "Remind me to water the plants." and one valid 0.1-second silent WAV made with the `wave` module.
4. Create src/control_center/routes/speech.py: `POST /speech/transcribe` and `POST /speech/speak`, in the form of routes/ideas.py. Include the module in src/control_center/app.py after `ideas`.
5. src/control_center/wiring.py: `speech=MockSpeech()`.
6. src/control_center/page_sources.py: "speech" in `ROUTE_MODULES` and labels `speech.speak` "reading replies aloud" and `speech.transcribe` "dictation". src/control_center/build.py: add an area after `/voice`: path "/speech", name "Dictation and read-aloud", phase "Arrives with stage V1, voice with Atlas (spec v2 14)", description "Speak to Atlas and hear replies, on this Mac only.", paths `("/speech",)` and `to_come="The microphone and read-aloud buttons in Chat, and dictation through the Mac bridge."`. The installed Brain then refuses both routes while they are on the mock. Add `"/speech": "not_built"` to `EXPECTED` in tests/control_center/test_page_sources.py.

## Tests
Create tests/control_center/test_rfv4_speech_contract.py:
Use the `client` fixture of tests/control_center/conftest.py.
- Both routes answer 200 with the mock's values, and the clip passes `aiplatform.voice.audio.check_wav`.
- An empty and an over-long body give 422.
- On the installed composition (the `installed` fixture's call in tests/control_center/test_page_sources.py) `build.derive(...).refusal("POST", "/speech/speak")` is not None, and `/voice` and `/speech` are "not_built".

## Read only these
- `cat src/control_center/routes/ideas.py`
- `sed -n '/^class Ideas/,/^    def start/p;/^class Backends/,$p' src/control_center/backends/protocols.py`
- `sed -n 24,44p src/control_center/app.py`
- `sed -n 112,125p src/control_center/wiring.py`
- `grep -n 'ROUTE_MODULES' -A20 src/control_center/page_sources.py`
- `grep -n '"/voice",' -A6 src/control_center/build.py`
- `grep -n 'Backends(' -r src tests`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
