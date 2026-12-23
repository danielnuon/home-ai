---
id: rw5-window-requests
kind: feature
risk: R2
priority: 7
steps: 60
minutes: 40
data_class: public
gates: [done:lr5-review-model]
allowed_paths:
  - scripts/local-coder/shim.py
  - tests/aiplatform/test_rw5_window_requests.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw5_window_requests.py tests/aiplatform/test_lr5_review_model.py
  - ruff check scripts/local-coder/shim.py tests/aiplatform/test_rw5_window_requests.py
  - ruff format --check scripts/local-coder/shim.py tests/aiplatform/test_rw5_window_requests.py
---
# Queue: ask the worker for the review window

## Goal
In scripts/local-coder/shim.py, next to `loaded_models`, add two functions. Move the token header and status request that `loaded_models` already has into a private helper that both use.

- `window_open(reviewers: Collection[str]) -> bool`: True when `/v1/status` says `"mode": "S"` and one of `reviewers` is in its `loaded` list. False on every error `loaded_models` turns into `[]`.
- `set_window(minutes: int) -> bool`: `POST http://127.0.0.1:8402/v1/mode` with the same `Authorization` header and `Content-Type: application/json`. Above 0 minutes the body is `{"mode": "S", "family": "REVIEW", "minutes": minutes}`, otherwise `{"mode": "L"}`. The timeout is 300 seconds, because loading a model takes a while. True on a 200 answer; False on `OSError` (which covers `urllib.error.HTTPError`) or `ValueError`. Never print or log the token.

## Tests
Create tests/aiplatform/test_rw5_window_requests.py. Import shim.py as tests/aiplatform/test_lr5_review_model.py does. Monkeypatch `WORKER_TOKEN` to a file in `tmp_path` and `urllib.request.urlopen` to a fake that records the request.
- `window_open`: mode S with a reviewer; mode S without one; mode L with one; invalid JSON; `OSError`; a missing token file.
- `set_window(270)` and `set_window(0)`: the method, URL, exact JSON body, header with the stripped token, and timeout; True on success.
- `set_window` returns False on an `HTTPError` 409, on `OSError` and without a token file.
- `loaded_models` still behaves as test_lr5_review_model.py says.

## Read only these
- `sed -n 1,75p scripts/local-coder/shim.py`
- `grep -n 'def test_\|^def \|^import\|spec_from_file' tests/aiplatform/test_lr5_review_model.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
