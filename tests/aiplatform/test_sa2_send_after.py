"""A message saved for after is sent once the reply has ended by itself (decision 270)."""

import threading
import time
from collections.abc import Callable
from typing import Any

import pytest

from aiplatform.pipeline_engine.lead_loop import TurnRequest
from aiplatform.pipeline_engine.model import ModelReply, Prompt, Stream
from aiplatform.pipeline_engine.standin import EngineParts, StandInOptions, build_standin
from aiplatform.pipeline_engine.store import Turn

WAIT = 5


class Held:
    """A model that waits at each answer until it is let go."""

    def __init__(self) -> None:
        """Nothing asked yet; every answer is held."""
        self.asked: list[str] = []
        self.started = threading.Semaphore(0)
        self.go = threading.Semaphore(0)
        self.tool: str | None = None
        self.error: Exception | None = None

    def reply(self, prompt: Prompt, stream: Stream | None = None) -> ModelReply:
        """Say what was asked, wait, then answer, call the tool once, or fail."""
        _ = stream
        self.asked.append(prompt.recent_turns[-1][1])
        self.started.release()
        assert self.go.acquire(timeout=WAIT)
        if self.error is not None:
            raise self.error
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
        assert time.monotonic() < deadline, "it never happened"
        time.sleep(0.005)


def asking(parts: EngineParts, model: Held, thread: str, text: str = "First") -> tuple[Turn, Any]:
    """Send a message and wait until the model writes. The reply, and what ends with it."""
    _, reply, done = parts.loop.submit(TurnRequest(thread, text))
    assert model.started.acquire(timeout=WAIT)
    return reply, done


def words(parts: EngineParts, thread: str) -> list[str]:
    """The Owner's messages in the thread."""
    return [t.text for t in parts.store.turns(thread) if t.author == "owner"]


def saved(parts: EngineParts, thread: str) -> list[str]:
    """What still waits."""
    return [m.text for m in parts.loop.later.waiting(thread)]


def test_a_saved_message_is_sent_and_answered_when_the_reply_ends() -> None:
    """It follows that reply, as if the Owner had sent it then."""
    parts, model, thread = start()
    reply, done = asking(parts, model, thread)
    parts.loop.later.add(thread, "Second")
    assert words(parts, thread) == ["First"]
    model.go.release(2)
    done.result(WAIT)
    until(lambda: len(model.asked) == 2 and not parts.loop.busy(thread))
    sent = next(t for t in parts.store.turns(thread) if t.text == "Second")
    assert (sent.author, sent.parent_id) == ("owner", reply.id)
    answer = next(t for t in parts.store.turns(thread) if t.parent_id == sent.id)
    assert (answer.author, answer.text, answer.state) == ("lead", "Fine.", "done")
    assert saved(parts, thread) == []


def test_the_second_message_waits_for_the_answer_to_the_first() -> None:
    """One at a time, oldest first."""
    parts, model, thread = start()
    asking(parts, model, thread)
    parts.loop.later.add(thread, "Second")
    parts.loop.later.add(thread, "Third")
    model.go.release()
    assert model.started.acquire(timeout=WAIT)
    assert (model.asked, saved(parts, thread)) == (["First", "Second"], ["Third"])
    model.go.release()
    assert model.started.acquire(timeout=WAIT)
    assert (model.asked, saved(parts, thread)) == (["First", "Second", "Third"], [])
    model.go.release()
    until(lambda: not parts.loop.busy(thread))
    states = [t.state for t in parts.store.turns(thread) if t.author == "lead"]
    assert states == ["done"] * 3


def test_a_stopped_reply_sends_nothing() -> None:
    """The Owner stopped the work; what waits needs "Send now"."""
    parts, model, thread = start()
    _, done = asking(parts, model, thread)
    parts.loop.later.add(thread, "Second")
    assert parts.loop.halt(thread)
    model.go.release()
    done.result(WAIT)
    assert (words(parts, thread), saved(parts, thread)) == (["First"], ["Second"])


def test_a_chat_closed_by_its_reply_sends_nothing() -> None:
    """A closed chat must not open again by itself."""
    parts, model, thread = start()
    model.tool = "work.propose_resolution"
    _, done = asking(parts, model, thread, "That's all, thanks")
    parts.loop.later.add(thread, "Second")
    model.go.release(2)
    done.result(WAIT)
    closed = parts.store.thread(thread)
    assert closed is not None
    assert closed["resolved_at"]
    assert (len(words(parts, thread)), saved(parts, thread)) == (1, ["Second"])


def test_another_chats_reply_sends_nothing_here() -> None:
    """Each chat has its own line."""
    parts, model, thread = start()
    other = parts.store.open_thread("atlas", "other")
    parts.loop.later.add(other, "For the other chat")
    _, done = asking(parts, model, thread)
    model.go.release()
    done.result(WAIT)
    assert words(parts, thread) == ["First"]
    assert (words(parts, other), saved(parts, other)) == ([], ["For the other chat"])


def test_brain_hears_about_the_message_that_was_sent() -> None:
    """Else an open page shows an answer to nothing."""
    parts, model, thread = start()
    heard: list[tuple[str, str]] = []
    parts.loop.listeners.append(lambda turn: heard.append((turn.author, turn.text)))
    _, done = asking(parts, model, thread)
    parts.loop.later.add(thread, "Second")
    model.go.release(2)
    done.result(WAIT)
    assert heard.count(("owner", "Second")) == 1
    until(lambda: not parts.loop.busy(thread))


def test_answering_names_the_reply_until_it_is_stopped() -> None:
    """A stopped reply may still be winding down, but nobody waits for it."""
    parts, model, thread = start()
    assert parts.loop.answering(thread) is None
    reply, done = asking(parts, model, thread)
    assert parts.loop.answering(thread) == reply.id
    parts.loop.halt(thread)
    assert parts.loop.busy(thread)
    assert parts.loop.answering(thread) is None
    model.go.release()
    done.result(WAIT)
    assert parts.loop.answering(thread) is None


def test_a_reply_that_broke_sends_nothing() -> None:
    """The next message would likely break too."""
    parts, model, thread = start()
    model.error = RuntimeError("gone")
    _, done = asking(parts, model, thread)
    parts.loop.later.add(thread, "Second")
    model.go.release()
    with pytest.raises(RuntimeError, match="gone"):
        done.result(WAIT)
    assert (words(parts, thread), saved(parts, thread)) == (["First"], ["Second"])


def test_a_newer_message_goes_before_a_saved_one() -> None:
    """Sending the saved one would stop the answer to what the Owner just asked."""
    parts, model, thread = start()
    reply, done = asking(parts, model, thread)
    model.go.release()
    done.result(WAIT)
    parts.loop.later.add(thread, "Second")
    asking(parts, model, thread, "Newer")
    parts.loop._send_next(reply)
    assert (words(parts, thread), saved(parts, thread)) == (["First", "Newer"], ["Second"])
    parts.loop.halt(thread)
    model.go.release()
    parts.loop.close()


def test_an_engine_that_closes_keeps_the_message_for_the_next_start() -> None:
    """The reply may end, but nobody would answer the next message."""
    parts, model, thread = start()
    _, done = asking(parts, model, thread)
    parts.loop.later.add(thread, "Second")
    closing = threading.Thread(target=parts.loop.close)
    closing.start()
    until(lambda: parts.loop._closing)
    model.go.release()
    done.result(WAIT)
    closing.join(WAIT)
    assert (words(parts, thread), saved(parts, thread)) == (["First"], ["Second"])
