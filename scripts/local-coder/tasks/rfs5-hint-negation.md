---
id: rfs5-hint-negation
kind: fix
risk: R1
priority: 62
steps: 50
minutes: 35
data_class: public
depends_on: [rfs4-owner-hint]
allowed_paths:
  - src/aiplatform/inference/owner_hint.py
  - tests/aiplatform/test_rfs5_hint_negation.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfs5_hint_negation.py tests/aiplatform/test_rfs4_owner_hint.py
  - ruff check src/aiplatform/inference/owner_hint.py tests/aiplatform/test_rfs5_hint_negation.py
  - ruff format --check src/aiplatform/inference/owner_hint.py tests/aiplatform/test_rfs5_hint_negation.py
  - mypy --follow-imports=silent src/aiplatform/inference/owner_hint.py
  - pydoclint src/aiplatform/inference/owner_hint.py
---
# Difficulty router: "don't think hard" typed on a phone

## Why
Phones type a curly apostrophe (U+2019). `owner_hint` in src/aiplatform/inference/owner_hint.py lists the straight apostrophe three times instead, so "don’t think hard" picks the strong model. "never" also matches the end of a longer word, so "whenever think hard" is read as a negation.

## Do
Replace the line that sets `negation_words` with this one, which writes the curly apostrophe as an escape so that it can't be lost again:
```
    negation_words = r"\b(?:don['\u2019]t|do\s+not|no\s+need\s+to|never)"
```
Python's `re` understands `\u2019` in a raw string. Change nothing else.

## Tests
Create tests/aiplatform/test_rfs5_hint_negation.py. Write the curly apostrophe as `\u2019` in ordinary strings.
- False: "don\u2019t think hard", "DON\u2019T think harder", "please don\u2019t\nuse the best model", "don't  think hard".
- True: "whenever think hard", "don\u2019t worry, think hard", "don\u2019t think hard. No, wait: think hard", "think hard, never mind".
- "text\n```\nthink hard\n```\nmore" is False and "```\nx\n```\nthink hard" is True.

## Read only these
- `cat src/aiplatform/inference/owner_hint.py`
- `sed -n 1,40p tests/aiplatform/test_rfs4_owner_hint.py`

## Boundaries
Edit in place; never rewrite a file you have only partly read. Only the listed paths; the existing tests must still pass unchanged. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
