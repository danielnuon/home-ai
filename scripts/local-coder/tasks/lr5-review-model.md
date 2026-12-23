---
id: lr5-review-model
kind: feature
risk: R2
priority: 6
steps: 80
minutes: 50
data_class: public
allowed_paths:
  - scripts/local-coder/run.py
  - scripts/local-coder/shim.py
  - scripts/local-coder/worker_shim.py
  - tests/aiplatform/test_lr5_review_model.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr5_review_model.py tests/aiplatform/test_local_coder_shim.py tests/aiplatform/test_jobs_shim_model.py tests/aiplatform/test_shim_retry_window.py tests/aiplatform/test_cli_image_config.py
  - ruff check scripts/local-coder/run.py scripts/local-coder/shim.py scripts/local-coder/worker_shim.py tests/aiplatform/test_lr5_review_model.py
  - ruff format --check scripts/local-coder/run.py scripts/local-coder/shim.py scripts/local-coder/worker_shim.py tests/aiplatform/test_lr5_review_model.py
  - mypy --follow-imports=silent scripts/local-coder/worker_shim.py
---
# Local coder: run a review with a named reviewer model

## Goal
A review runs on a different model from the coder. Add an optional reviewer model that travels from run.py through the shim to the worker call. Without it, every command line, call and result stays exactly as today.

1. `scripts/local-coder/worker_shim.py`:
   - Add `REVIEW_REASONING = 2000` with a docstring: thinking tokens per step of a review, a third of the coder's, because the reviewer model writes about a quarter as fast.
   - `to_call(body, review_model: str = "")`: when `review_model` is not empty, `family=Family.REVIEW`, `model=review_model` and `reasoning_budget=REVIEW_REASONING`; otherwise the call is unchanged (`Call.model` defaults to `""`).
   - `Shim.__init__(self, worker, key, review_model: str = "")` stores it; `_next_call` passes it to `to_call`.
   - `main`: `--review-model` (default `""`), passed to `Shim`.
2. `scripts/local-coder/shim.py`:
   - `start_shim(log, review_model: str = "")` appends `["--review-model", review_model]` to the command when it is not empty.
   - `loaded_models() -> list[str]`: GET `http://127.0.0.1:8402/v1/status` with the header `Authorization: Bearer <WORKER_TOKEN text, stripped>` and a 2 second timeout; return the strings in the JSON object's `loaded` list. Return `[]` on `OSError`, `ValueError`, a reply that is not an object, or a `loaded` that is not a list. Never print or log the token.
3. `scripts/local-coder/run.py`:
   - `--review-model` (default `""`).
   - `start_server(log, review_model: str = "")`: when it is not empty, `sys.exit("a review needs the MLX worker, which is not up")` unless `worker_up()`; then return `start_shim(log, review_model)`, turning a `RuntimeError` into `sys.exit(str(err))`. A review never uses a stock server, which would run the coder's model.
   - Use `args.review_model or MODEL` in the three places that name the model of the run: `timeline.start(...)`, `model_name=f"openai/..."` and the result's `"model"`. Leave `MODEL` itself and `cli_config_refusal` alone.

## Tests
Create tests/aiplatform/test_lr5_review_model.py. Import worker_shim as tests/aiplatform/test_local_coder_shim.py does (its first 20 lines), and shim.py the same way. run.py imports packages the sandbox may not have: do not import it. Check it with `ast` or `subprocess.run([sys.executable, ...])` only if tests/aiplatform/test_cli_image_config.py already does so; reading its text is enough to assert that `MODEL` is unchanged and that `args.review_model or MODEL` appears three times.
- `to_call` without a model: family CODE, model `""`, reasoning budget `REASONING_BUDGET`. With "qwen3.6-27b": family REVIEW, that model, `REVIEW_REASONING`; every other field equals the coder call's.
- A `Shim` with a review model sends REVIEW calls (use the `FakeWorker` pattern, or call `_next_call`).
- `start_shim`: monkeypatch `subprocess.Popen` and `urllib.request.urlopen`; the command has no `--review-model` by default and ends with `["--review-model", "m"]` when given.
- `loaded_models`: monkeypatch `WORKER_TOKEN` to a file in `tmp_path` and `urllib.request.urlopen` to a fake. Cases: names returned; the header carries the stripped token; non-string entries dropped; `loaded` missing or not a list, a JSON list instead of an object, invalid JSON, `OSError` and a missing token file all give `[]`.

## Read only these
- `cat scripts/local-coder/shim.py`
- `sed -n '/^REASONING_BUDGET/,/^def /p' scripts/local-coder/worker_shim.py`
- `sed -n '/^def to_call/,/^def /p' scripts/local-coder/worker_shim.py`
- `sed -n '/^class Shim/,/def _next_call/p' scripts/local-coder/worker_shim.py`
- `sed -n '/^def main/,$p' scripts/local-coder/worker_shim.py`
- `grep -n 'MODEL\|start_server' scripts/local-coder/run.py`
- `sed -n '/^def start_server/,/^def /p' scripts/local-coder/run.py`
- `sed -n '/^def parse_args/,/^def /p' scripts/local-coder/run.py`
- `sed -n 1,60p tests/aiplatform/test_local_coder_shim.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
