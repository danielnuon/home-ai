"""Refuse a completed reply still reported as answering.

When the store marks a reply "done" but the loop hasn't retired it yet,
chat.later must refuse instead of accepting.
"""

import os

from aiplatform.pipeline_engine.lead_loop import TurnRequest
from tests.aiplatform.test_sa2_send_after import WAIT, asking, start


def test_refuse_completed_reply_still_answering() -> None:
    """A reply marked done in store but not retired by loop must refuse chat.later."""
    parts, model, thread = start()
    try:
        _, done_a = asking(parts, model, thread, "A")
        owner_b, reply_b, _ = parts.loop.submit(TurnRequest(thread, "B"))
        model.go.release(1)
        done_a.result(WAIT)
        assert model.started.acquire(timeout=WAIT)
        parts.store.update_turn(reply_b.id, "Fine.", "done")
        assert parts.loop.answering(thread) == reply_b.id
        result = parts.endpoints.handle(
            os.getuid(),
            {
                "op": "chat.later",
                "thread": thread,
                "lead": "atlas",
                "turn": owner_b.id,
            },
        )
        assert result == {
            "ok": False,
            "error": "refused",
            "reason": "That message is no longer being answered.",
        }
        assert parts.loop.later.waiting(thread) == []
        assert parts.loop.answering(thread) == reply_b.id
    finally:
        model.go.release(12)
        parts.loop.close()
