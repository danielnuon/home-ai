"""Explicit send, removal and caller isolation for messages saved for after."""

import os
import threading
import time
from collections.abc import Callable

from aiplatform.pipeline_engine.later import GONE
from aiplatform.pipeline_engine.model import ModelReply, Prompt, Stream
from aiplatform.pipeline_engine.standin import EngineParts, StandInOptions, build_standin

WAIT = 5


class Held:
    """A model that waits at each answer until it is let go."""

    def __init__(self) -> None:
        """Nothing asked yet; every answer is held."""
        self.asked: list[str] = []
        self.started = threading.Semaphore(0)
        self.go = threading.Semaphore(0)
        self.tool: str | None = None

    def reply(self, prompt: Prompt, stream: Stream | None = None) -> ModelReply:
        """Say what was asked, wait, then answer, call the tool once, or fail."""
        _ = stream
        self.asked.append(prompt.recent_turns[-1][1])
        self.started.release()
        assert self.go.acquire(timeout=WAIT)
        tool, self.tool = self.tool, None
        return ModelReply(tool=tool) if tool else ModelReply("Fine.")


def start() -> tuple[EngineParts, Held, str]:
    """The engine on the held model, with an open thread."""
    model = Held()
    parts = build_standin(StandInOptions(words=model))
    return parts, model, parts.store.open_thread("atlas", "test")


def until(ready: Callable[[], bool]) -> None:
    """Wait for something that another thread does."""
    deadline = time.monotonic() + WAIT
    while not ready():
        assert time.monotonic() < deadline
        time.sleep(0.005)


def words(parts: EngineParts, thread: str) -> list[str]:
    """The Owner's messages in the thread."""
    return [t.text for t in parts.store.turns(thread) if t.author == "owner"]


def saved(parts: EngineParts, thread: str) -> list[str]:
    """What still waits."""
    return [m.text for m in parts.loop.later.waiting(thread)]


def _no_later(op: str) -> None:
    """Verify chat.later_send/remove refuse with None, '', [], cross-thread id."""
    parts, model, thread = start()
    try:
        for later in [None, "", []]:
            r = parts.endpoints.handle(os.getuid(), {"op": op, "thread": thread, "later": later})
            assert r == {"ok": False, "error": "refused", "reason": GONE}
        other = parts.store.open_thread("atlas", "other")
        msg = parts.loop.later.add(other, "other")
        r = parts.endpoints.handle(os.getuid(), {"op": op, "thread": thread, "later": msg.id})
        assert r == {"ok": False, "error": "refused", "reason": GONE}
        assert saved(parts, thread) == []
        assert saved(parts, other) == ["other"]
    finally:
        model.go.release(12)
        parts.loop.close()


def test_later_send_refuses_when_no_later() -> None:
    """chat.later_send with missing later, None, empty string, and empty list refuse."""
    _no_later("chat.later_send")


def test_later_remove_refuses_when_no_later() -> None:
    """chat.later_remove with missing later, None, empty string, and empty list refuse."""
    _no_later("chat.later_remove")


def test_seed_two_waiting_messages() -> None:
    """Two messages saved for after; chat.thread shows them with only id and text."""
    parts, model, thread = start()
    try:
        parts.loop.later.add(thread, "First")
        parts.loop.later.add(thread, "Second")
        assert saved(parts, thread) == ["First", "Second"]
        result = parts.endpoints.handle(
            os.getuid(), {"op": "chat.thread", "lead": "atlas", "thread": thread}
        )
        later = result["thread"]["later"]
        assert len(later) == 2
        for item in later:
            assert set(item.keys()) == {"id", "text"}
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
            os.getuid(), {"op": "chat.later_remove", "thread": thread, "later": msg2.id}
        )
        assert r == {"ok": True, "thread_id": thread}
        assert saved(parts, thread) == ["First"]

        r = parts.endpoints.handle(
            os.getuid(), {"op": "chat.later_send", "thread": thread, "later": msg1.id}
        )
        assert r == {"ok": True, "thread_id": thread}

        assert saved(parts, thread) == []
        assert words(parts, thread) == ["First"]
        assert model.asked == ["First"]

        r = parts.endpoints.handle(
            os.getuid(), {"op": "chat.later_remove", "thread": thread, "later": msg2.id}
        )
        assert r == {"ok": False, "error": "refused", "reason": GONE}
        r = parts.endpoints.handle(
            os.getuid(), {"op": "chat.later_send", "thread": thread, "later": msg1.id}
        )
        assert r == {"ok": False, "error": "refused", "reason": GONE}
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
            uid, {"op": "chat.later_send", "thread": thread, "later": msg.id}
        )
        assert r == {"ok": False, "error": "forbidden"}
        r = parts.endpoints.handle(
            uid, {"op": "chat.later_remove", "thread": thread, "later": msg.id}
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
