---
id: ir2t-idea-list-routes
kind: test
risk: R1
priority: 5
steps: 50
minutes: 35
data_class: public
depends_on: [ir1-idea-routes, im2-mock-revise]
allowed_paths:
  - tests/control_center/test_ir2_idea_list_routes.py
checks:
  - python -m pytest -q tests/control_center/test_ir2_idea_list_routes.py
  - ruff check tests/control_center/test_ir2_idea_list_routes.py
  - ruff format --check tests/control_center/test_ir2_idea_list_routes.py
---
# Idea chat: route tests for list and revise

## Goal
Test the two new idea routes through the app on the mock backends, set up exactly as tests/control_center/test_ir1_idea_routes.py does.

## Tests
Create tests/control_center/test_ir2_idea_list_routes.py:
- GET /api/v1/idea-chats starts as {"ideas": []}; after two starts it lists both, newest first, each with exactly the keys id, title and state.
- Its state follows the idea: asking, framed after /frame, confirmed after /confirm.
- POST /api/v1/idea-chats/<id>/revise {"text": "Drop the second assumption"} on a framed idea returns 200, state "framed" and the change as the last turn.
- revise on an asking idea returns 409, on a confirmed one 409, on an unknown id 404, with "" and with 4001 characters 422.
- After a revise, confirm returns "confirmed".

## Read only these
- `cat src/control_center/routes/ideas.py`
- `cat src/control_center/contract/ideas.py`
- `cat tests/control_center/test_ir1_idea_routes.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
All checks pass.
