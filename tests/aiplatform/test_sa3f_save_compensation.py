"""A save refusal preserves earlier waiting messages (decision 270)."""

import os
from typing import Any

import pytest

from aiplatform.pipeline_engine.later import FULL
from aiplatform.pipeline_engine.lead_loop import TurnRequest
from tests.aiplatform.test_sa2_send_after import WAIT, asking, saved, start


@pytest.mark.parametrize(
    "case,expected",
    [
        pytest.param("full", FULL, id="full"),
        pytest.param("halt", "That message is no longer being answered.", id="halt"),
    ],
)
def test_save_refusal_preserves_waiting(case: str, expected: str) -> None:
    """A save refusal preserves earlier waiting messages."""
    parts, model, thread = start()
    _reply_a, done_a = asking(parts, model, thread, "A")
    owner_b, reply_b, _done_b = parts.loop.submit(TurnRequest(thread, "B"))
    model.go.release(1)
    done_a.result(WAIT)
    assert model.started.acquire(timeout=WAIT)
    for i in range(5 if case == "full" else 1):
        parts.loop.later.add(thread, f"Waiting {i}")
    assert saved(parts, thread) == [f"Waiting {i}" for i in range(5 if case == "full" else 1)]
    patch: Any = None
    if case == "halt":
        patch = pytest.MonkeyPatch()
        patch.setattr(parts.loop, "halt", lambda tid: False)
    try:
        result = parts.endpoints.handle(
            os.getuid(),
            {"op": "chat.later", "lead": "atlas", "thread": thread, "turn": owner_b.id},
        )
        assert result == {"ok": False, "error": "refused", "reason": expected}
        assert saved(parts, thread) == [f"Waiting {i}" for i in range(5 if case == "full" else 1)]
        assert parts.loop.answering(thread) == reply_b.id
    finally:
        if patch is not None:
            patch.undo()
        model.go.release(12)
        parts.loop.close()
