"""Verify the fallback window is short, isolated, and triggered only by usable retries."""

from typing import Any

from tests.aiplatform.test_local_coder_shim import FakeWorker, Token, record, ws


class _Script(FakeWorker):
    """Return a sequence of capped and successful answers without loading a model."""

    def __init__(self, replies: list[tuple[str, str]]) -> None:
        """Store one (stop reason, response) per actual generation."""
        super().__init__([])
        self.replies = iter(replies)

    def run(self, call: Any) -> list[Any]:
        """Record each generation and feed the next response into the stream."""
        self.calls.append(call)
        stop, text = next(self.replies)
        call.on_token(Token(text, reasoning=False), 0)
        return [record(stop)]


_BODY = {"messages": [{"role": "user", "content": "test"}]}
_CAP = ("cap", " ")
_ANSWER = ("finished", "ready")


def test_success_breaks_the_streak_before_shortening_retries() -> None:
    """One good normal response must separate two otherwise eligible empty caps."""
    worker = _Script([_CAP, _ANSWER, _ANSWER, _CAP, _ANSWER, _CAP, _ANSWER, _ANSWER])
    shim = ws.Shim(worker, "k")
    for _ in range(5):
        assert shim.complete(_BODY)["choices"][0]["message"]["content"] == "ready"
    assert [c.think for c in worker.calls] == [True, False, True, True, False, True, False, False]


def test_empty_fallback_does_not_start_the_window() -> None:
    """A retry that also failed is no reason to prefer direct mode."""
    worker = _Script([_CAP, _ANSWER, _CAP, _CAP, _ANSWER])
    shim = ws.Shim(worker, "k")
    for _ in range(3):
        shim.complete(_BODY)
    assert [c.think for c in worker.calls] == [True, False, True, False, True]


def test_unusable_direct_answer_ends_the_window() -> None:
    """An empty direct reply resumes normal generation at the next request, without a loop."""
    worker = _Script([_CAP, _ANSWER, _CAP, _ANSWER, _CAP, _ANSWER])
    shim = ws.Shim(worker, "k")
    for _ in range(4):
        shim.complete(_BODY)
    assert [c.think for c in worker.calls] == [True, False, True, False, False, True]
    assert all(
        c.task_id == ws.RUN_ID and c.messages == tuple(_BODY["messages"]) for c in worker.calls
    )
