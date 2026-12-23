---
id: rw5b-window-types
kind: fix
risk: R2
priority: 1
steps: 35
minutes: 25
data_class: public
depends_on: [rw5-window-requests]
allowed_paths:
  - scripts/local-coder/shim.py
  - tests/aiplatform/test_rw5_window_requests.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw5_window_requests.py tests/aiplatform/test_lr5_review_model.py
  - ruff check scripts/local-coder/shim.py tests/aiplatform/test_rw5_window_requests.py
  - ruff format --check scripts/local-coder/shim.py tests/aiplatform/test_rw5_window_requests.py
  - mypy --follow-imports=silent scripts/local-coder/shim.py
---
# Queue: pass the type check for the review window calls

## Findings
1. `mypy --follow-imports=silent scripts/local-coder/shim.py` fails: `_fetch_status` returns a bare `dict`, and `set_window` returns `Any` where it promises `bool`. CI runs this check.
2. No test covers `window_open` when `loaded` is not a list, or `set_window(1)`.
3. The test file has a helper nobody calls, `_make_fake_urlopen`, and a made-up `FakeHTTPError` in place of the real error.

## Goal
1. scripts/local-coder/shim.py: `_fetch_status` returns `dict[str, Any] | None` (import `Any` from typing), and `set_window` returns `bool(resp.status == 200)`. Change nothing else there.
2. tests/aiplatform/test_rw5_window_requests.py:
   - Delete `_make_fake_urlopen` and `FakeHTTPError`. `test_set_window_http_error_409` raises `urllib.error.HTTPError(req.full_url, 409, "Conflict", Message(), None)`, with `Message` from email.message.
   - Add a test: status `{"mode": "S", "loaded": "model-a"}` gives `window_open(["model-a"])` False.
   - Add a test: `set_window(1)` sends exactly `{"mode": "S", "family": "REVIEW", "minutes": 1}`.
   - Add a test: a 202 answer to `set_window(5)` gives False (`FakeResp(b"{}", status=202)`).
   Remove no other test.

## Read only these
- `sed -n '1,20p;/^def _fetch_status/,/^def loaded_models/p' scripts/local-coder/shim.py`
- `sed -n '/^def set_window/,$p' scripts/local-coder/shim.py`
- `sed -n 1,72p tests/aiplatform/test_rw5_window_requests.py`
- `sed -n '/^def test_set_window_0/,/^def test_set_window_oserror/p' tests/aiplatform/test_rw5_window_requests.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
