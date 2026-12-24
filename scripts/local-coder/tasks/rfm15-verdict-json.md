---
id: rfm15-verdict-json
kind: fix
risk: R1
priority: 62
steps: 50
minutes: 35
data_class: public
depends_on: [rfm10-triage-reply]
allowed_paths:
  - src/aiplatform/jobs/triage_reply.py
  - tests/aiplatform/test_rfm15_verdict_json.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm15_verdict_json.py tests/aiplatform/test_rfm10_triage_reply.py
  - ruff check src/aiplatform/jobs/triage_reply.py tests/aiplatform/test_rfm15_verdict_json.py
  - ruff format --check src/aiplatform/jobs/triage_reply.py tests/aiplatform/test_rfm15_verdict_json.py
  - mypy --follow-imports=silent src/aiplatform/jobs/triage_reply.py
  - pydoclint src/aiplatform/jobs/triage_reply.py
---
# Maintenance: read verdicts that mention code

## Why
`_extract_json` in src/aiplatform/jobs/triage_reply.py counts braces and looks for a code fence anywhere, also inside the recommendation. Good replies are refused when the recommendation says "Add the missing } in x", "Remove the { there" or "Use ```x``` here". A finding about code will often say such things. The recommendation may also hold the control character U+0085 or U+202E, which turns text around on screen.

## Do in src/aiplatform/jobs/triage_reply.py
1. Add near the top:
```
_FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)
"""One Markdown code fence around the whole reply."""
_CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u200e\u200f\u2028-\u202e\u2066-\u2069]")
"""Control characters other than a newline, and marks that reorder or break text."""
```
2. Replace the body of `_extract_json` with the lines below and delete its Raises section. `json.loads` already refuses text after the object and a second object.
```
    stripped = reply.strip()
    fence = _FENCE.fullmatch(stripped)
    return fence.group(1) if fence else stripped
```
3. In `_check_recommendation` replace the loop over characters with one check: raise the same ValueError when `_CONTROL.search(recommendation)` finds something.
4. Delete `_triage_messages` and its comment at the end of the file. Import `triage_messages` from `aiplatform.jobs.maintenance_triage` at the top and call it in `verdict_messages`; there is no import circle.

## Tests
Create tests/aiplatform/test_rfm15_verdict_json.py:
- The three recommendations quoted above parse, bare and inside a ```json fence, and come back unchanged.
- These raise ValueError: two objects; two fences one after the other; text before the object; an array; a fence that is never closed; recommendations with "\t", "\x7f", "\x85", "\u2028" and "\u202e" in the middle.
- Limits: a reply of exactly 10,000 characters (pad a good one with spaces) parses and 10,001 is refused; a `failing_test` of 300 and a recommendation of 1,000 characters parse.
- `verdict_messages`: the system message is exactly the one of `triage_messages(finding)` followed by "\n\n" and FORMAT.
- `proven_test` gives exactly "" when only one thing is wrong and the evidence does list the test: category "style"; `failing_test` ""; a location of another file.

## Read only these
- `cat src/aiplatform/jobs/triage_reply.py`
- `sed -n 1,50p tests/aiplatform/test_rfm10_triage_reply.py`

## Boundaries
Edit in place; never rewrite a file you have only partly read. Only the listed paths; the existing tests must still pass unchanged. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
