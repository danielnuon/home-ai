---
id: lr5b-pass-review-model
kind: feature
risk: R2
priority: 6
steps: 50
minutes: 35
data_class: public
depends_on: [lr5-review-model]
allowed_paths:
  - scripts/local-coder/run.py
  - scripts/local-coder/worker_shim.py
  - tests/aiplatform/test_lr5_review_model.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr5_review_model.py tests/aiplatform/test_local_coder_shim.py tests/aiplatform/test_jobs_shim_model.py tests/aiplatform/test_shim_retry_window.py tests/aiplatform/test_cli_image_config.py
  - ruff check scripts/local-coder/run.py scripts/local-coder/worker_shim.py tests/aiplatform/test_lr5_review_model.py
  - ruff format --check scripts/local-coder/run.py scripts/local-coder/worker_shim.py tests/aiplatform/test_lr5_review_model.py
  - mypy --follow-imports=silent scripts/local-coder/worker_shim.py
---
# Local coder: really run the review on the reviewer model

## Goal
`run.py --review-model m` writes `m` into its result, but its `main` calls `start_server` without the model. The review would run on the coder's model while the result names the reviewer.

1. scripts/local-coder/run.py, `main`: pass `args.review_model` as the second argument of the one `start_server(...)` call. Add `help="review with this worker model instead of the coder's"` to `--review-model`. Change nothing else.
2. scripts/local-coder/worker_shim.py, `to_call`: the two `return Call(...)` blocks repeat each other. Build the coder's call once as `call`; without `review_model` return it, otherwise return `dataclasses.replace(call, family=Family.REVIEW, model=review_model, reasoning_budget=REVIEW_REASONING)`.

## Tests
Change only tests/aiplatform/test_lr5_review_model.py. Remove no test.
- run.py: parse its text with `ast` (do not import it). Inside the function `main` there is exactly one call to the name `start_server`; it has two arguments and `ast.unparse` of the second is `args.review_model`. This test must fail without the fix.
- `to_call` with a body that has messages and tools, once without and once with a model: `dataclasses.replace(coder, family=Family.REVIEW, model="qwen3.6-27b", reasoning_budget=ws.REVIEW_REASONING) == review`, and `prompt_tokens` is greater than 0 and smaller than the length of the body's JSON.
- `worker_shim.main`: set `LOCAL_CODER_SHIM_KEY` to 40 characters with `monkeypatch.setenv`, write a token file in `tmp_path`, and replace `ws._Server` with a fake that records its arguments and has a `serve_forever` that does nothing. With `["--port", "1", "--token-file", <file>, "--review-model", "m"]` the recorded `Shim` has `review_model` "m"; without the option it is "".
- `test_start_shim_no_review_model` and `test_start_shim_with_review_model`: use `tmp_path` instead of the fixed files in /tmp, and drop `contextlib.suppress(Exception)`, which hides a failure; assert that the returned port is an int above 0.
- `test_loaded_models_header_carries_stripped_token`: also assert that the address is `http://127.0.0.1:8402/v1/status` and the timeout is 2.

## Read only these
- `grep -n 'start_server\|review.model' scripts/local-coder/run.py`
- `sed -n '/^def to_call/,/^def /p' scripts/local-coder/worker_shim.py`
- `sed -n '/^def main/,$p' scripts/local-coder/worker_shim.py`
- `sed -n '/^# --- start_shim/,/^def test_loaded_models_drops/p' tests/aiplatform/test_lr5_review_model.py`
- `sed -n '/^def start_shim/,/^def loaded_models/p' scripts/local-coder/shim.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
