---
id: px1-persona-fuzz
kind: test
priority: 32
steps: 90
minutes: 40
data_class: public
allowed_paths:
  - tests/aiplatform/test_personas_fuzz.py
checks:
  - python -m pytest -q tests/aiplatform/test_personas_fuzz.py
  - ruff check tests/aiplatform/test_personas_fuzz.py
  - ruff format --check tests/aiplatform/test_personas_fuzz.py
---
# Fuzz tests for the persona file parser

## Goal
Spec v2 §6: persona files (`personas/*.md`) are parsed by `aiplatform.personas.parse`. Add
Hypothesis fuzz tests in a new file `tests/aiplatform/test_personas_fuzz.py`.

## How to work
- Read ONLY `sed -n 1,70p src/aiplatform/personas.py` and `sed -n 1,25p personas/po-9-ledger.md`.
  Do not read other files.
- Write tests only. Do not change any file under `src/`. If a test you wrote fails
  because the code is wrong, keep the test, mark it `@pytest.mark.xfail(strict=True,
  reason="...")` with the reason in one line, and say so in your final message.
- Every test function has a one-line docstring and `-> None`. Use plain `assert`.
- Tests must check real values (exact results), not just "no exception" or "is a list".
- Run `ruff format` on your test file before finishing.

## Tests (about 6)
`from aiplatform.personas import PersonaError, parse`; `VALID =
Path("personas/po-9-ledger.md").read_text()`.
1. `parse(VALID)` works (sanity).
2. `@given(st.text(max_size=400))`: `parse(text)` returns or raises PersonaError only.
3. `@given(st.text(max_size=60))`: replacing the `grants:` line's value in VALID with the
   text returns or raises PersonaError only, and when it returns, its `grants` is a subset of
   `PROFILES["P17"].tools` (`from aiplatform.tool_server.identity import PROFILES`).
4. Adding `burst: true` to a persona whose `class_max` is `restricted` raises PersonaError.
5. `context_cap` values 1023 and 131073 raise; 1024 and 131072 parse.
6. A repeated key raises PersonaError.

