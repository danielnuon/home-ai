"""Tests for capping repeated empty completions without changing any other run."""

import importlib.util
from pathlib import Path
from typing import Any

# ruff: noqa: E402
_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "worker_shim.py"
_SPEC = importlib.util.spec_from_file_location("worker_shim", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ws = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ws)

from tests.aiplatform.test_local_coder_shim import CapThenAnswer


def test_two_successive_empty_caps_trigger_no_thinking_for_three_requests() -> None:
    """Two successive empty caps with usable fallback responses trigger direct no-thinking.

    Calls for only the next three requests on that shim, then try thinking again.

    Assert the exact call.think flags after six requests are
    [True, False, True, False, False, False, False, True, False].

    Assert every no-thinking call uses reasoning_budget None, each returned content is
    'Answer.', and a new independent shim starts with [True, False].
    """
    worker = CapThenAnswer([])
    shim = ws.Shim(worker, "k" * 40)
    body: dict[str, Any] = {"messages": [{"role": "user", "content": "hello"}]}

    # Request 1: cap then retry
    r1 = shim.complete(body)
    assert r1["choices"][0]["message"]["content"] == "Answer."

    # Request 2: cap then retry
    r2 = shim.complete(body)
    assert r2["choices"][0]["message"]["content"] == "Answer."

    # Requests 3-5: no-thinking mode (3 requests)
    r3 = shim.complete(body)
    assert r3["choices"][0]["message"]["content"] == "Answer."

    r4 = shim.complete(body)
    assert r4["choices"][0]["message"]["content"] == "Answer."

    r5 = shim.complete(body)
    assert r5["choices"][0]["message"]["content"] == "Answer."

    # Request 6: try thinking again
    r6 = shim.complete(body)
    assert r6["choices"][0]["message"]["content"] == "Answer."

    # Assert exact call.think flags after six requests
    think_flags = [c.think for c in worker.calls]
    assert think_flags == [True, False, True, False, False, False, False, True, False]

    # Assert every no-thinking call uses reasoning_budget None
    for call in worker.calls:
        if not call.think:
            assert call.reasoning_budget is None

    # A new independent shim starts with [True, False]
    new_worker = CapThenAnswer([])
    new_shim = ws.Shim(new_worker, "k" * 40)
    new_shim.complete(body)
    assert [c.think for c in new_worker.calls] == [True, False]
