---
id: a1-shim-tests
kind: tests
allowed_paths:
  - tests/aiplatform/test_local_coder_shim.py
checks:
  - python -m pytest -q tests/aiplatform/test_local_coder_shim.py
  - ruff check tests/aiplatform/test_local_coder_shim.py
  - ruff format --check tests/aiplatform/test_local_coder_shim.py
---
# Add unit tests for the local coder's worker shim

## Goal
`scripts/local-coder/worker_shim.py` turns OpenAI chat-completions requests into calls on the
platform's MLX worker and has no tests. Read it in full first, then
`src/aiplatform/pipeline_engine/engine_model.py` (`parse_reply`, `visible`) and
`src/aiplatform/inference/ledger.py` (`CallRecord`).

## Do
Create `tests/aiplatform/test_local_coder_shim.py`. The module lives in a folder with a hyphen,
so load it like this at the top of the test file:

```python
import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "worker_shim.py"
_SPEC = importlib.util.spec_from_file_location("worker_shim", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ws = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ws)
```

Use exactly these helpers after the loader:

```python
def record(stop_reason: str = "finished") -> CallRecord:
    """One ledger record with fixed counts."""
    return CallRecord(
        time="2026-12-04T00:00:00+00:00",
        model="m",
        family="CODE",
        role="local-coder",
        task_id=None,
        prompt_tokens=10,
        cached_tokens=0,
        prefill_tokens=10,
        reasoning_tokens=1,
        answer_tokens=5,
        prefill_ms=1.0,
        decode_ms=1.0,
        queue_wait_ms=0.0,
        streams=1,
        stop_reason=stop_reason,
        pool_mode="L",
    )


class FakeWorker:
    """Feeds scripted tokens to the call and returns one record."""

    def __init__(self, script: list[tuple[str, bool, int]]) -> None:
        self.script = script
        self.call: Any = None

    def run(self, call: Any) -> list[CallRecord]:
        self.call = call
        for text, reasoning, attempt in self.script:
            call.on_token(Token(text, reasoning=reasoning), attempt)
        return [record()]
```

Tests 7, 8 and 10 build `ws.Shim(FakeWorker([...]), key)` and call `complete` or go over HTTP;
never build a `Call` by hand and never replace `run`.

Tests, each with a one-line docstring:
1. `to_call` with an assistant message whose tool call has `"arguments": "{\"command\": \"ls\"}"`
   gives that message's `tool_calls[0]["function"]["arguments"] == {"command": "ls"}`.
2. `to_call` turns `"content": None` into `""`, and sets `family` to `Family.CODE`,
   `priority` to `Priority.BATCH`, `think` to `True` and `role` to `"local-coder"`.
3. `to_call` raises `ValueError` when `messages` is missing, and when it is `["text"]`
   (use `pytest.mark.parametrize`).
4. `to_completion` on `'Looking.\n<tool_call>{"name": "bash", "arguments": {"command": "pytest -q"}}</tool_call>'`
   gives `finish_reason == "tool_calls"`, one tool call named `bash`, `json.loads` of its
   `arguments` equal to `{"command": "pytest -q"}`, an `id` starting with `call_`, and content `"Looking."`.
5. `to_completion` on plain text `"All done."` gives `finish_reason == "stop"`, content `"All done."`
   and no `tool_calls` key; with `record("cap")` it gives `"length"`.
6. `to_completion` usage: `prompt_tokens == 10`, `completion_tokens == 6`, `total_tokens == 16`.
7. `Shim.complete` leaves reasoning tokens out: script `("thinking", True, 0)`, `("All done.", False, 0)`;
   the content is `"All done."`.
8. `Shim.complete` keeps only the last attempt's words: script `("first", False, 0)`,
   `("second", False, 1)`; the content is `"second"`.
9. `Shim.authorized` is true for `"Bearer " + key`, false for `None`, `""`, `"Bearer wrong"` and
   the bare key (parametrize).
10. Over real loopback HTTP: start `ws._Server(0, ws.Shim(FakeWorker(...), key))` with
    `serve_forever` in a daemon thread, `server.shutdown()` at the end. With `urllib.request`:
    `GET /v1/models` without a header gives HTTP 401; with the header gives 200;
    `POST /v1/chat/completions` with the header and a small valid body gives 200 and a tool call;
    the same POST with `"stream": true` gives 400. Use a key of 40 `"k"` characters.

## How to work
- Read only what you need: `cat scripts/local-coder/worker_shim.py`, then
  `sed -n 60,110p src/aiplatform/pipeline_engine/engine_model.py` and
  `grep -n "class CallRecord" -A20 src/aiplatform/inference/ledger.py`. The imports you need are
  `Token` from `aiplatform.inference.engine`, `CallRecord` from `aiplatform.inference.ledger`,
  `Family` from `aiplatform.inference.families` and `Priority` from `aiplatform.inference.worker`, plus `Any` from `typing`.
  Do not read other source files.
- Write the file in three parts, each one short tool call: first the imports, loader, helpers and
  tests 1-3 (`cat <<'EOF' > file`); then tests 4-8 (`cat <<'EOF' >> file`); then tests 9-10
  (`>>`). Run pytest on the file after each part and fix failures before the next part.
- Keep every tool call under about 120 lines.

## Do not
Change any file other than the new test file. Do not change `worker_shim.py`. No network beyond
127.0.0.1.

## Done when
Every command under `checks` passes.
