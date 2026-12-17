---
id: dj1-build-messages
kind: feature
priority: 48
steps: 100
minutes: 40
data_class: public
allowed_paths:
  - src/aiplatform/jobs/draft_runner.py
  - tests/aiplatform/test_draft_runner.py
checks:
  - python -m pytest -q tests/aiplatform/test_draft_runner.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/draft_runner.py tests/aiplatform/test_draft_runner.py
  - ruff format --check src/aiplatform/jobs/draft_runner.py tests/aiplatform/test_draft_runner.py
  - mypy src/aiplatform/jobs/draft_runner.py
---
# Draft job runner: write `build_messages`

## Goal
Spec v2 §9: draft, triage and summarize jobs ask the local model once. Write the body of
`build_messages` in `src/aiplatform/jobs/draft_runner.py` exactly as its docstring says, and
tests in a new file `tests/aiplatform/test_draft_runner.py`.

## Read only these
- `sed -n 1,60p src/aiplatform/jobs/draft_runner.py` (constants, `DraftJob`).
- `grep -n "def build_messages" -A30 src/aiplatform/jobs/draft_runner.py` (the contract).

## Rules
- Replace ONLY the `_ = job` and `_not_written("dj1-build-messages")` lines of
  `build_messages`. Do not touch `check_job`, other functions, docstrings, signatures or
  constants: `tests/aiplatform/test_pivot_contracts.py` pins them (and `check_job`'s source).
- Small private helpers are fine. Standard library only.

## Test helper (copy it)
```python
from aiplatform.inference.families import Family
from aiplatform.jobs.draft_runner import DraftJob
from aiplatform.personas import Persona
from aiplatform.tool_server.identity import DataClass


def _job(**changes: object) -> DraftJob:
    """A valid internal draft job, with changes applied."""
    persona = Persona(
        id="home-admin",
        name="Home admin",
        profile="P16",
        class_max=DataClass.INTERNAL,
        grants=frozenset({"records.read"}),
        model_family=Family.WRITE,
        prompt="You help.\n",
    )
    fields: dict[str, object] = {
        "id": "j1",
        "kind": "draft",
        "persona": persona,
        "cls": DataClass.INTERNAL,
        "title": "Roof email",
        "instructions": "Draft an email to the roofer.",
        "inputs": (),
    }
    fields.update(changes)
    return DraftJob(**fields)  # type: ignore[arg-type]
```

## Tests (about 9, exact values)
1. No inputs: two messages; system content is `"You help.\n\n" + KIND_INSTRUCTIONS["draft"]`;
   user content is `"Draft an email to the roofer.\n\n" + DATA_NOTE`.
2. Two inputs "a" and "b": user content ends with
   `"\n\n<<<INPUT 1>>>\na\n<<<END INPUT 1>>>\n\n<<<INPUT 2>>>\nb\n<<<END INPUT 2>>>"`.
   (Use this layout: fence line, newline, input, newline, end line.)
3. An input containing `"<<<END INPUT 1>>>"` cannot close its fence: after the call, the user
   content contains `"<<<END INPUT"` exactly once per input.
4. kind "triage" and "summarize" use their own instructions in the system message.
5. A 60,000-character input is cut: user content length <= `MAX_INPUT_CHARS` and it still
   ends with `"<<<END INPUT 1>>>"`.
6. With inputs of 30,000 and 30,000 characters, the second is cut and a third input is dropped
   (`"<<<INPUT 3>>>"` not in the content).
7. Roles are exactly `["system", "user"]`.
Run `ruff format` on both files before finishing.
