---
id: ju10t-usage-handoff
kind: tests
risk: R0
priority: 5
steps: 45
minutes: 30
data_class: public
allowed_paths:
  - tests/aiplatform/test_queue_invalid_usage.py
  - tests/aiplatform/test_queue_usage_handoff.py
checks:
  - python -m pytest -q tests/aiplatform/test_queue_invalid_usage.py tests/aiplatform/test_queue_usage_handoff.py
  - ruff check tests/aiplatform/test_queue_invalid_usage.py tests/aiplatform/test_queue_usage_handoff.py
  - ruff format --check tests/aiplatform/test_queue_invalid_usage.py tests/aiplatform/test_queue_usage_handoff.py
---
# Test that the runner's token counts reach metrics.jsonl

## Goal
The queue writes token counts to `metrics.jsonl`, but no test covers the step that copies them from the runner's result, or the invalid values. Create two new test files. Do not change any other file; the code already works.

## Read only these
- `sed -n 1,45p tests/aiplatform/test_local_queue_metrics.py` (for `queue_with(tmp_path, **specs)` and how the file gets `tq`)
- `cat tests/aiplatform/test_queue_attempt_usage.py`

## Do
1. Create `tests/aiplatform/test_queue_invalid_usage.py`. Import `queue_with` as test_queue_attempt_usage.py does. Each test calls `q._write_metrics({"id": "demo"}, outcome)` and reads the one record with `m = json.loads((q.root / "metrics.jsonl").read_text())`. Two parametrized tests:
   - Counts, with `outcome = {"ok": True, "usage": usage}`. Expected `(calls, tokens_in, cached_tokens, tokens_out)`:
     - usage `"bad"`: all None
     - usage `{"calls": 0, "tokens_in": True, "cached_tokens": -3, "tokens_out": 1.25}`: `(0, None, None, None)`
     - usage `{"calls": 1, "tokens_in": 0, "cached_tokens": 0, "tokens_out": 5}`: `(1, 0, 0, 5)`
     - no `usage` key: all None
   - Model, with `outcome = {"ok": True, "model": model}`. **The model goes in the outcome, not in the task.** Expected: None gives None; `"a" * 121` gives None; `"a" * 120` is kept; `"a b"` gives None; `""` gives None; `123` gives None; `"a/b.1-x_y"` is kept.
2. Create `tests/aiplatform/test_queue_usage_handoff.py`. Make a queue with one task `demo` and `task = q.claim(q.load("demo"))`. With monkeypatch, replace `tq.run_agent` by `lambda *a: (result, "")` and `tq.subprocess.run` by a function returning `subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")`. Use:
   `result = {"exit_status": "LimitsExceeded", "steps": 5, "minutes": 1.5, "task_dir": "x", "model": "m/one", "usage": {"calls": 2, "tokens_in": 200, "cached_tokens": 80, "tokens_out": 20}}`
   Call `outcome = tq.execute(task, "origin/main", q)` then `q.finish(task, outcome)`. Assert the metrics record has result `"failed"`, exit_status `"LimitsExceeded"`, steps 5, minutes 1.5, model `"m/one"`, calls 2, tokens_in 200, cached_tokens 80, tokens_out 20. Assert `outcome["task_dir"] == "x"`.

## Done when
Every check passes in /work.
