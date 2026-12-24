---
id: vt4-dictate-docstring
kind: fix
risk: R1
priority: 62
steps: 25
minutes: 20
data_class: public
depends_on: [vt3-local-speech-turn]
allowed_paths:
  - src/aiplatform/voice/turn.py
checks:
  - pydoclint src/aiplatform/voice/turn.py
  - python -m pytest -q tests/aiplatform/test_vt3_local_speech_turn.py
  - ruff check src/aiplatform/voice/turn.py
  - ruff format --check src/aiplatform/voice/turn.py
---
# Speech turn: a docstring that passes the lint

## Why
`dictate` in src/aiplatform/voice/turn.py has no `raise` statement, so `pydoclint` refuses its Raises section and CI would fail. The code is right.

## Do
In the docstring of `dictate`, delete the whole Raises section and the blank line before it. After "are propagated unchanged." add the sentence "A missing file raises ``FileNotFoundError`` before either runner is called." Keep lines within 100 characters.

## Read only these
- `cat src/aiplatform/voice/turn.py`

## Boundaries
Change only docstrings, in place; no code. Never rewrite a file you have only partly read. Only the listed path. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages.

## Done when
All checks pass.
