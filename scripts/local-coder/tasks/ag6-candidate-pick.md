---
id: ag6-candidate-pick
kind: feature
risk: R2
priority: 70
steps: 50
minutes: 35
data_class: public
depends_on: [ag5-candidate-rules]
allowed_paths:
  - src/aiplatform/aivault/candidates.py
  - tests/aiplatform/test_ag6_candidate_pick.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag6_candidate_pick.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/candidates.py tests/aiplatform/test_ag6_candidate_pick.py
  - ruff format --check src/aiplatform/aivault/candidates.py tests/aiplatform/test_ag6_candidate_pick.py
  - mypy --follow-imports=silent src/aiplatform/aivault/candidates.py
  - pydoclint src/aiplatform/aivault/candidates.py
---
# Suggestions: give every rule a turn

## Goal
Write the bodies this file marks with `_not_written("ag6-candidate-pick")`, exactly as their docstrings say. It is `pick` in src/aiplatform/aivault/candidates.py. No other stub is left after this one, so `_not_written` and its import go too.

## Tests
Create tests/aiplatform/test_ag6_candidate_pick.py.
- Two rules with two candidates each come out alternating, in the order of `RULES` and not of the input.
- 10 candidates of one rule: turns 0, 1 and 2 give 4, 4 and 2 of them, all different, and turn 3 is turn 0 again.
- 5 candidates for each of the 8 rules: 20 come out at turn 0, at least two of each rule; at turn 1 each rule gives its fifth, so 8 come out.
- Nothing in gives nothing out. The input isn't changed.
- A Hypothesis test (`max_examples=100`): the result has no repeats, only given candidates, and at most 20; and over as many turns as the largest rule has pages, every candidate of a rule appears at least once when only that rule is given.

## Read only these
- `sed -n 1,75p src/aiplatform/aivault/candidates.py`
- `sed -n '/^def pick/,$p' src/aiplatform/aivault/candidates.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
