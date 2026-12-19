"""Tests for capping repeated empty completions without changing any other run."""

from tests.aiplatform.test_local_coder_shim import CapThenAnswer, ws


def test_two_successive_empty_caps_trigger_no_thinking_for_three_requests() -> None:
    """The next three requests use direct mode before retrying normal generation."""
    worker = CapThenAnswer([])
    shim = ws.Shim(worker, "k" * 40)
    body = {"messages": [{"role": "user", "content": "hello"}]}
    for _ in range(6):
        reply = shim.complete(body)
        assert reply["choices"][0]["message"]["content"] == "Answer."

    think_flags = [c.think for c in worker.calls]
    assert think_flags == [True, False, True, False, False, False, False, True, False]

    for call in worker.calls:
        if not call.think:
            assert call.reasoning_budget is None

    new_worker = CapThenAnswer([])
    new_shim = ws.Shim(new_worker, "k" * 40)
    new_shim.complete(body)
    assert [c.think for c in new_worker.calls] == [True, False]
