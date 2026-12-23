---
id: ir1-idea-routes
kind: test
risk: R1
priority: 5
steps: 60
minutes: 45
data_class: public
depends_on: [im1-mock-ideas]
allowed_paths:
  - tests/control_center/test_ir1_idea_routes.py
checks:
  - python -m pytest -q tests/control_center/test_ir1_idea_routes.py
  - ruff check tests/control_center/test_ir1_idea_routes.py
  - ruff format --check tests/control_center/test_ir1_idea_routes.py
---
# Idea chat: route tests on the mock

## Goal
Create tests/control_center/test_ir1_idea_routes.py that drives the idea routes in src/control_center/routes/ideas.py through the app with the mock backends, the same way an existing route test does (copy the client fixture from the file named below). Tests:
- POST /api/v1/idea-chats {"text": "Track my reading"} returns 200 with state "asking" and one planner turn.
- GET /api/v1/idea-chats/<id> returns the same body; GET /api/v1/idea-chats/idea-mock-99 returns 404.
- POST .../answer {"text": "frame it"} returns state "framed"; POST .../confirm returns "confirmed" and a non-empty request_rel; a second confirm returns 409.
- POST .../frame on an asking idea returns "framed".
- POST /api/v1/idea-chats with "" or a 4001-character text returns 422.
- POST .../answer on a framed idea returns 409.

## Read only these
- `cat src/control_center/routes/ideas.py`
- `cat src/control_center/contract/ideas.py`
- `grep -n "def client\|TestClient\|create_app\|Tailscale" tests/control_center/test_vault_routes.py | head -20`

## Boundaries
Only the listed path. No network, no new packages, only made-up values.

## Done when
All checks pass.
