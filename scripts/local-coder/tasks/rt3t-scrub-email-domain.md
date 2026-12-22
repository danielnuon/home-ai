---
id: rt3t-scrub-email-domain
kind: tests
risk: R0
priority: 3
steps: 30
minutes: 25
data_class: public
depends_on: [rt1t-scrub-payload]
allowed_paths:
  - tests/aiplatform/test_router_prompt_recheck.py
checks:
  - python -m pytest --collect-only -q tests/aiplatform/test_router_prompt_recheck.py
  - grep -q 'sample@mailbox.test' tests/aiplatform/test_router_prompt_recheck.py
  - '! grep -q "example\.org" tests/aiplatform/test_router_prompt_recheck.py'
  - grep -q 'Hello, my api_key' tests/aiplatform/test_router_prompt_recheck.py
  - ruff check tests/aiplatform/test_router_prompt_recheck.py
  - ruff format --check tests/aiplatform/test_router_prompt_recheck.py
---
# Use a planted address the scrubber really flags

## Goal
Edit tests/aiplatform/test_router_prompt_recheck.py, which already exists on this branch. Make two changes and nothing else.

1. Set `EMAIL = "sample@mailbox.test"`. The scrubber deliberately allows `example.org`, `example.com` and `example.net` (see `DEFAULT_ALLOWED_EMAIL_DOMAINS`), so the current address never makes rule 5 refuse. That makes the test wrong, not the router.
2. The two tests named `test_dirty_payload_cloud_context_*` send the clean word "test". Change their message content to `"Hello, my api_key=sk-test-0123456789abcdef0123"` so the payload really is dirty. Keep their expected rules: 1 for `CloudContext()` and 2 for the all-true restricted context. Rules 1 and 2 come before rule 5, so they must still win.

Do not change any other assertion. The router change that makes these pass is reviewed separately, so pytest may still fail on this branch. Only the listed checks must pass.

## Read only these
- `sed -n 1,40p tests/aiplatform/test_router_prompt_recheck.py`
- `sed -n 70,98p tests/aiplatform/test_router_prompt_recheck.py`
- `sed -n 34,37p src/aiplatform/inference/scrubber.py`

## Boundaries
Only the listed path. No new packages, no network, no private data: use only made-up values.

## Done when
Every check above passes in /work. Then submit.
