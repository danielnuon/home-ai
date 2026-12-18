---
id: jr2-shim-model
kind: feature
priority: 41
steps: 70
minutes: 35
data_class: public
allowed_paths:
  - src/aiplatform/jobs/__main__.py
  - tests/aiplatform/test_jobs_shim_model.py
checks:
  - python -m pytest -q tests/aiplatform/test_jobs_shim_model.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs tests/aiplatform/test_jobs_shim_model.py
  - mypy src/aiplatform/jobs
  - "! grep -n 'jr2-shim-model' src/aiplatform/jobs/__main__.py"
---
# Non-code jobs: write ShimModel.complete

## Goal
Write the body of `ShimModel.complete` in `src/aiplatform/jobs/__main__.py` exactly as the
class docstring says, with `http.client` (no new dependencies), and tests. Write the body only:
no docstring, signature or constant changes. Remove the `_ = (...)` line. If `_not_written` has
no callers left after your change and after jr1's, leave it anyway (Claude removes it).

## Read only these
- `grep -n "class ShimModel" -A30 src/aiplatform/jobs/__main__.py`
- `grep -n "MODEL_TIMEOUT_S" src/aiplatform/jobs/__main__.py`

## Tests (`tests/aiplatform/test_jobs_shim_model.py`, about 8)
Run a real `http.server.ThreadingHTTPServer` on `127.0.0.1` port 0 in a thread that records the
request and answers with a set status and body.
1. Sends POST to `/v1/chat/completions` with the bearer header and the JSON body (model,
   messages, max_tokens, stream false).
2. Returns the content stripped; a leading `<think>...</think>` block is removed.
3. Status 500, non-JSON body, missing `choices`, and non-string content each raise
   RuntimeError, and the key never appears in the message.
4. `url="http://example.com:1"` and `url="https://127.0.0.1:1"` raise ValueError and the
   server gets no request.
