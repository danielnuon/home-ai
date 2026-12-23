---
id: vb7-brief-lint
kind: fix
risk: R1
priority: 11
steps: 20
minutes: 15
data_class: public
depends_on: [vb5-closed-status]
allowed_paths:
  - src/aiplatform/personal/vault_brief.py
checks:
  - ruff check src/aiplatform/personal/vault_brief.py
  - ruff format --check src/aiplatform/personal/vault_brief.py
  - mypy --follow-imports=silent src/aiplatform/personal/vault_brief.py
  - pydoclint src/aiplatform/personal/vault_brief.py
  - python -m pytest -q tests/aiplatform/test_vb1_brief_lines.py tests/aiplatform/test_vb2_principal_groups.py tests/aiplatform/test_vault_brief_roundtrip.py
---
# Vault brief: one condition instead of two

## Finding
`ruff check` with this repository's settings refuses `note_lines` in src/aiplatform/personal/vault_brief.py: the branch `elif note.type == "obligation":` holds only one `if`.

## Goal
Make it one condition: `elif (note.type == "obligation" and note.due is not None and note.due <= today + timedelta(days=LOOKAHEAD_DAYS)):`, formatted by `ruff format`, with the `results.append(...)` one level less deep. The result is the same for every note. Change nothing else.

## Read only these
- `sed -n '/^def note_lines/,/^def note_groups/p' src/aiplatform/personal/vault_brief.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_*contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
