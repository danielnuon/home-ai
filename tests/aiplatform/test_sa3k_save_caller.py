"""Refuse the wrong caller and wrong lead before saving an interruption."""

import os

from tests.aiplatform.test_sa2_send_after import start


def test_save_caller_refuses_wrong_caller_and_lead() -> dict:
    """Refuse unauthorized callers and wrong leads, keep state unchanged."""
    parts, _model, thread = start()
    parts.loop.later.add(thread, "waiting")
    try:
        result = parts.endpoints.handle(
            os.getuid() + 1,
            {
                "op": "chat.later",
                "thread": thread,
                "turn": "missing",
                "lead": "atlas",
            },
        )
        assert result == {"ok": False, "error": "forbidden"}
        result = parts.endpoints.handle(
            os.getuid(),
            {
                "op": "chat.later",
                "thread": thread,
                "turn": "missing",
                "lead": "foreman",
            },
        )
        assert result == {"ok": False, "error": "refused", "reason": "Foreman has no such thread."}
        assert parts.loop.later.waiting(thread) == [
            m for m in parts.loop.later.waiting(thread) if m.text == "waiting"
        ]
    finally:
        parts.loop.close()
    return {"ok": True}
