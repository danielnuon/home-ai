---
id: rfv4-speech-contract
kind: feature
risk: R1
priority: 66
steps: 70
minutes: 45
data_class: public
gates: [done:rfv1-wav-check]
allowed_paths:
  - src/control_center/contract/speech.py
  - src/control_center/backends/protocols.py
  - src/control_center/backends/mock/speech.py
  - src/control_center/wiring.py
  - tests/control_center/test_rfv4_speech_contract.py
checks:
  - python -m pytest -q tests/control_center/test_rfv4_speech_contract.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/contract/speech.py src/control_center/backends/protocols.py src/control_center/backends/mock/speech.py src/control_center/wiring.py tests/control_center/test_rfv4_speech_contract.py
  - ruff format --check src/control_center/contract/speech.py src/control_center/backends/protocols.py src/control_center/backends/mock/speech.py src/control_center/wiring.py tests/control_center/test_rfv4_speech_contract.py
  - mypy --follow-imports=silent src/control_center/contract/speech.py src/control_center/backends/protocols.py src/control_center/backends/mock/speech.py src/control_center/wiring.py
  - pydoclint src/control_center/contract/speech.py src/control_center/backends/protocols.py src/control_center/backends/mock/speech.py src/control_center/wiring.py
---
# Voice: the speech contract and its mock

## Goal
Add dictation and read-aloud to Brain's contract. The next task adds the routes. This has nothing to do with the old voice profiles under `/voice`; leave those alone.
1. Create src/control_center/contract/speech.py: `MAX_AUDIO_BASE64 = 16_000_000`; `Dictation(ContractModel)` with `audio_base64: str` (1 to MAX_AUDIO_BASE64 characters); `Transcript(ContractModel)` with `text: str`; `SpeakRequest(ContractModel)` with `text: str` (1 to 20,000 characters); `SpokenReply(ContractModel)` with `clips: list[str]` (base64 WAV, in order). Each class and the module get a docstring.
2. src/control_center/backends/protocols.py: `class Speech(Protocol)` with `transcribe(self, body: Dictation) -> Transcript` ("Text for the message box; the Owner edits and sends it. It is never sent or taken as an approval by itself.") and `speak(self, body: SpeakRequest) -> SpokenReply`. Add `speech: Speech` as the last field of `Backends`.
3. Create src/control_center/backends/mock/speech.py: `MockSpeech` answers "Remind me to water the plants." and one valid 0.1-second silent WAV made with the `wave` module.
4. src/control_center/wiring.py: `speech=MockSpeech()`.

## Tests
Create tests/control_center/test_rfv4_speech_contract.py:
- `build_mock_backends().speech` answers both calls with the mock's values, and the clip passes `aiplatform.voice.audio.check_wav`.
- An empty and an over-long `audio_base64` and `text` raise pydantic's ValidationError.

## Read only these
- `sed -n '/^class Ideas/,/^    def start/p;/^class Backends/,$p' src/control_center/backends/protocols.py`
- `sed -n 1,20p src/control_center/contract/ideas.py`
- `sed -n 112,125p src/control_center/wiring.py`
- `grep -n 'Backends(' -r src tests`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
