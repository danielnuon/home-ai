---
id: rfm10-triage-reply
kind: feature
risk: R1
priority: 65
steps: 70
minutes: 45
data_class: public
gates: [done:mt3-register-results]
allowed_paths:
  - src/aiplatform/jobs/triage_reply.py
  - tests/aiplatform/test_rfm10_triage_reply.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm10_triage_reply.py
  - ruff check src/aiplatform/jobs/triage_reply.py tests/aiplatform/test_rfm10_triage_reply.py
  - ruff format --check src/aiplatform/jobs/triage_reply.py tests/aiplatform/test_rfm10_triage_reply.py
  - mypy --follow-imports=silent src/aiplatform/jobs/triage_reply.py
  - pydoclint src/aiplatform/jobs/triage_reply.py
---
# Maintenance: ask for a triage verdict and read it

## Goal
Create src/aiplatform/jobs/triage_reply.py.
- `FORMAT`: a constant that asks for exactly one JSON object `{"real": true or false, "failing_test": "<pytest node id or empty>", "recommendation": "<one or two sentences>"}` and nothing else.
- `verdict_messages(finding: Finding) -> list[dict[str, str]]`: `maintenance_triage.triage_messages(finding)` with `"\n\n" + FORMAT` added to the system message. The user message is unchanged.
- Frozen dataclass `Verdict(real: bool, failing_test: str, recommendation: str)`.
- `parse_verdict(reply: str) -> Verdict`: accept the object alone or inside one Markdown code fence, with blank space around it. Raise `ValueError` for a reply over 10,000 characters, anything else around the object, other or missing keys, a `real` that is not a bool, a non-string, a blank recommendation or one over 1,000 characters, a `failing_test` over 300 characters, or control characters other than a newline in the recommendation. Strip the strings. `RecursionError` becomes `ValueError`.
- `proven_test(finding: Finding, verdict: Verdict) -> str`: the verdict's `failing_test` only when `real` is true, the finding's category is `bug` and the scanner itself listed that exact text in `finding.evidence`, and the text starts with `finding.location + "::"`; else "". A model's claim alone never counts as proof.

## Tests
Create tests/aiplatform/test_rfm10_triage_reply.py:
- The messages hold FORMAT once, and the finding's JSON is unchanged.
- A bare object and a fenced one parse; each refusal above has a case, including two objects and `"real": 1`.
- `proven_test`: a match; a mypy finding (also `bug`) whose evidence line `a.py:3: error: x::y  [misc]` the model repeats gives ""; a test the scanner did not list; `real` false; a category other than bug.
- Hypothesis (at most 150 examples): any text gives a Verdict or ValueError, nothing else.

## Read only these
- `sed -n '/^def triage_messages/,$p' src/aiplatform/jobs/maintenance_triage.py`
- `sed -n '/^class Finding:/,/^def priority/p' src/aiplatform/maintenance/findings.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
