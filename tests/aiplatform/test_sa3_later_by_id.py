"""Explicit send, removal and caller isolation for messages saved for after."""

import os

from aiplatform.pipeline_engine.later import GONE
from tests.aiplatform.test_sa2_send_after import saved, start, until, words


def _no_later(op: str) -> None:
    """Verify chat.later_send/remove refuse with absent later, None, '', [], cross-thread id."""
    parts, model, thread = start()
    try:
        msg1 = parts.loop.later.add(thread, "First")
        msg2 = parts.loop.later.add(thread, "Second")
        assert saved(parts, thread) == ["First", "Second"]
        later: str | list[str] | None
        for later in [None, "", []]:
            r = parts.endpoints.handle(
                os.getuid(), {"op": op, "lead": "atlas", "thread": thread, "later": later}
            )
            assert r == {"ok": False, "error": "refused", "reason": GONE}
        r = parts.endpoints.handle(os.getuid(), {"op": op, "lead": "atlas", "thread": thread})
        assert r == {"ok": False, "error": "refused", "reason": GONE}
        other = parts.store.open_thread("atlas", "other")
        msg = parts.loop.later.add(other, "other")
        r = parts.endpoints.handle(
            os.getuid(), {"op": op, "lead": "atlas", "thread": thread, "later": msg.id}
        )
        assert r == {"ok": False, "error": "refused", "reason": GONE}
        assert saved(parts, thread) == ["First", "Second"]
        assert saved(parts, other) == ["other"]
        assert words(parts, thread) == []
        assert msg1.id is not None
        assert msg2.id is not None
    finally:
        model.go.release(12)
        parts.loop.close()


def test_later_send_refuses_when_no_later() -> None:
    """chat.later_send with absent later, None, empty string, and empty list refuse."""
    _no_later("chat.later_send")


def test_later_remove_refuses_when_no_later() -> None:
    """chat.later_remove with absent later, None, empty string, and empty list refuse."""
    _no_later("chat.later_remove")


def test_seed_two_waiting_messages() -> None:
    """Two messages saved for after; chat.thread shows them with only id and text."""
    parts, model, thread = start()
    try:
        msg1 = parts.loop.later.add(thread, "First")
        msg2 = parts.loop.later.add(thread, "Second")
        assert saved(parts, thread) == ["First", "Second"]
        result = parts.endpoints.handle(
            os.getuid(), {"op": "chat.thread", "lead": "atlas", "thread": thread}
        )
        later = result["later"]
        assert len(later) == 2
        expected = [
            {"id": msg1.id, "text": "First"},
            {"id": msg2.id, "text": "Second"},
        ]
        assert later == expected
    finally:
        model.go.release(12)
        parts.loop.close()


def test_remove_second_then_send_first() -> None:
    """Remove the second by id, send the first; repeats refuse with GONE."""
    parts, model, thread = start()
    try:
        msg1 = parts.loop.later.add(thread, "First")
        msg2 = parts.loop.later.add(thread, "Second")
        assert saved(parts, thread) == ["First", "Second"]

        r = parts.endpoints.handle(
            os.getuid(),
            {"op": "chat.later_remove", "lead": "atlas", "thread": thread, "later": msg2.id},
        )
        assert r == {"ok": True, "thread_id": thread}
        assert saved(parts, thread) == ["First"]

        r = parts.endpoints.handle(
            os.getuid(),
            {"op": "chat.later_send", "lead": "atlas", "thread": thread, "later": msg1.id},
        )
        assert r == {"ok": True, "thread_id": thread}

        assert saved(parts, thread) == []
        assert model.started.acquire(timeout=5)
        r = parts.endpoints.handle(
            os.getuid(),
            {"op": "chat.later_remove", "lead": "atlas", "thread": thread, "later": msg2.id},
        )
        assert r == {"ok": False, "error": "refused", "reason": GONE}
        r = parts.endpoints.handle(
            os.getuid(),
            {"op": "chat.later_send", "lead": "atlas", "thread": thread, "later": msg1.id},
        )
        assert r == {"ok": False, "error": "refused", "reason": GONE}
        model.go.release()
        until(lambda: not parts.loop.busy(thread))
        assert words(parts, thread) == ["First"]
        assert model.asked == ["First"]
    finally:
        model.go.release(12)
        parts.loop.close()


def test_later_ops_forbidden_for_another_uid() -> None:
    """For chat.later_send, chat.later_remove assert another uid gets forbidden."""
    parts, model, thread = start()
    try:
        msg = parts.loop.later.add(thread, "Wait")
        uid = os.getuid() + 1
        r = parts.endpoints.handle(
            uid, {"op": "chat.later_send", "lead": "atlas", "thread": thread, "later": msg.id}
        )
        assert r == {"ok": False, "error": "forbidden"}
        r = parts.endpoints.handle(
            uid, {"op": "chat.later_remove", "lead": "atlas", "thread": thread, "later": msg.id}
        )
        assert r == {"ok": False, "error": "forbidden"}
        assert saved(parts, thread) == ["Wait"]
    finally:
        model.go.release(12)
        parts.loop.close()


def test_later_ops_foreman_refused() -> None:
    """Authorized Brain calling lead foreman against the atlas thread gets refused."""
    parts, model, thread = start()
    try:
        msg = parts.loop.later.add(thread, "Wait")
        r = parts.endpoints.handle(
            os.getuid(),
            {
                "op": "chat.later_send",
                "lead": "foreman",
                "thread": thread,
                "later": msg.id,
            },
        )
        assert r == {"ok": False, "error": "refused", "reason": "Foreman has no such thread."}
        r = parts.endpoints.handle(
            os.getuid(),
            {
                "op": "chat.later_remove",
                "lead": "foreman",
                "thread": thread,
                "later": msg.id,
            },
        )
        assert r == {"ok": False, "error": "refused", "reason": "Foreman has no such thread."}
        assert saved(parts, thread) == ["Wait"]
    finally:
        model.go.release(12)
        parts.loop.close()
