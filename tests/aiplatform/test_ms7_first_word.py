"""Tests for the first-word times the worker service writes for chat (ms7)."""

import json
import time
from pathlib import Path
from typing import Any

import pytest

from aiplatform.inference.client import RemoteWorker
from aiplatform.inference.engine import Token
from aiplatform.inference.families import Family
from aiplatform.inference.first_word import DEFAULT_PATH, FirstWord, append
from aiplatform.inference.ledger import CallRecord
from aiplatform.inference.service import WorkerService, serve
from aiplatform.inference.worker import Call, EngineFailed, Priority
from aiplatform.pipeline_engine.standin import standin_lock
from tests.aiplatform.test_inference_engine_service import TOKEN, script_worker

SECRET = "blue-heron"


def timer_at(*seconds: float) -> FirstWord:
    """A timer whose clock reads ``seconds``, one value per look."""
    times = iter(seconds)
    return FirstWord(clock=lambda: next(times))


def record(**fields: Any) -> CallRecord:
    """A finished call's record."""
    base: dict[str, Any] = {"time": "t", "model": "m", "family": "CONVERSE", "role": "Atlas"}
    return CallRecord(**(base | {"stop_reason": "finished"} | fields))


def test_first_token_and_first_word_are_told_apart() -> None:
    """Thinking and blank tokens start the first number, only an answer sets the second."""
    timer = timer_at(10.0, 10.25, 10.5, 11.0)
    timer.token(Token("hm", reasoning=True))
    timer.token(Token("\n"))
    assert (timer.first_token_ms, timer.first_word_ms) == (250.0, None)
    timer.token(Token("Hi"))
    timer.token(Token(" there"))  # the clock has no more values: later tokens don't look at it
    assert (timer.first_token_ms, timer.first_word_ms) == (250.0, 1000.0)


def test_a_line_holds_numbers_and_names_only() -> None:
    """The first attempt gives the sizes, the last one the stop reason; no words are kept."""
    timer = timer_at(1.0, 1.1)
    timer.token(Token(SECRET))
    call = Call(Family.CONVERSE, "A" * 50, 9, messages=({"role": "user", "content": SECRET},))
    first = record(prompt_tokens=7, cached_tokens=3, streams=5, stop_reason="loop")
    line = timer.line(call, [first, record(prompt_tokens=8, streams=1)])
    assert SECRET not in json.dumps(line)
    assert line.pop("time").endswith("+00:00")
    assert line == {
        "family": "CONVERSE",
        "role": "A" * 40,
        "first_token_ms": 100.0,
        "first_word_ms": 100.0,
        "prompt_tokens": 7,
        "cached_tokens": 3,
        "streams": 5,
        "stop_reason": "finished",
    }


def test_a_failed_call_has_a_line_without_numbers() -> None:
    """No record and no token: the reason is ``error`` and every number is None."""
    line = timer_at(1.0).line(Call(Family.CONVERSE, "Atlas", 9), [])
    assert line.pop("stop_reason") == "error"
    numbers = ("first_token_ms", "first_word_ms", "prompt_tokens", "cached_tokens", "streams")
    assert [line[name] for name in numbers] == [None] * 5


def test_a_write_error_does_not_reach_the_call(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A missing folder is logged by the error's name, without the path."""
    append(tmp_path / "gone" / "x.jsonl", {"a": 1})
    assert "first-word time not written: FileNotFoundError" in caplog.text
    assert str(tmp_path) not in caplog.text


def test_the_default_file_is_in_the_workers_log_folder() -> None:
    """The installer makes this folder, so an update from Brain needs no desk step."""
    assert DEFAULT_PATH.parts[-5:] == (
        "Library",
        "Logs",
        "aiplatform",
        "mlx-worker",
        "first-word.jsonl",
    )


def lines_of(path: Path, count: int) -> list[dict[str, Any]]:
    """The file's lines, once ``count`` are there: they are written after the reply is sent."""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        lines = path.read_text().splitlines() if path.exists() else []
        if len(lines) >= count:
            return [json.loads(line) for line in lines]
        time.sleep(0.01)
    raise AssertionError(f"fewer than {count} lines")


def test_the_service_writes_chat_calls_only(tmp_path: Path) -> None:
    """A batch call leaves no line, a chat call and a failing one leave one each."""
    path = tmp_path / "first-word.jsonl"
    service = WorkerService(script_worker(delay=0.01), TOKEN, path)
    server = serve(service, port=0)
    client = RemoteWorker(standin_lock(), TOKEN, port=server.server_address[1], timeout_s=10)

    def ask(text: str, priority: Priority) -> None:
        messages = ({"role": "user", "content": text},)
        client.run(Call(Family.CONVERSE, "Atlas", 10, priority=priority, messages=messages))

    try:
        ask("hi", Priority.BATCH)
        ask("hi", Priority.INTERACTIVE)
        (chat,) = lines_of(
            path, 1
        )  # Written after the reply, so wait or the next call can overtake.
        with pytest.raises(EngineFailed):
            ask("boom", Priority.INTERACTIVE)
        _, failed = lines_of(path, 2)
    finally:
        server.shutdown()
    assert (chat["role"], chat["stop_reason"], chat["prompt_tokens"]) == ("Atlas", "finished", 7)
    assert chat["streams"] == 1
    assert 0 < chat["first_token_ms"] == chat["first_word_ms"] < 5000
    assert (failed["stop_reason"], failed["first_token_ms"]) == ("error", None)


def test_no_file_means_no_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A service without a file, as in every other test, writes nothing."""
    monkeypatch.chdir(tmp_path)
    service = WorkerService(script_worker(), TOKEN)
    service.note_first_word(Call(Family.CONVERSE, "Atlas", 9), FirstWord(), [])
    assert list(tmp_path.iterdir()) == []
