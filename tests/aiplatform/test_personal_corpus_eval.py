"""Tests for WorkerReader.complete and main (spec 25.1)."""

import json
from pathlib import Path

from aiplatform.inference.engine import Token
from aiplatform.inference.families import Family
from aiplatform.inference.worker import Call, Priority
from aiplatform.personal import corpus_eval


class FakeWorker:
    """Records the call and feeds it fixed tokens."""

    def __init__(self, tokens: list[Token]) -> None:
        """Feed ``tokens`` to each call."""
        self.tokens = tokens
        self.calls: list[Call] = []

    def run(self, call: Call) -> None:
        """Record ``call`` and stream the tokens to it."""
        self.calls.append(call)
        for i, token in enumerate(self.tokens):
            call.on_token(token, i)


def test_complete_joins_non_reasoning_tokens() -> None:
    """WorkerReader.complete joins only non-reasoning tokens."""
    worker = FakeWorker(
        [
            Token("think", reasoning=True),
            Token("Hel"),
            Token("lo"),
        ]
    )
    reader = corpus_eval.WorkerReader(worker)
    result = reader.complete("sys", "user")
    assert result == "Hello"


def test_complete_sends_correct_call() -> None:
    """The call has the expected family, role, priority, task_id, messages and prompt_tokens."""
    worker = FakeWorker([])
    reader = corpus_eval.WorkerReader(worker)
    reader.complete("sys", "user")
    call = worker.calls[0]
    assert call.family == Family.EXTRACT
    assert call.role == "reader"
    assert call.priority == Priority.BATCH
    assert call.task_id == "corpus-eval"
    assert call.messages == (
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "user"},
    )
    assert call.prompt_tokens == (len("sys") + len("user")) // corpus_eval.CHARS_PER_TOKEN


def test_complete_no_tokens_gives_empty_string() -> None:
    """No tokens give an empty string."""
    worker = FakeWorker([])
    reader = corpus_eval.WorkerReader(worker)
    result = reader.complete("sys", "user")
    assert result == ""


def test_main_success(tmp_path: Path, capsys: object) -> None:
    """Main returns 0, stdout is JSON with failed == [], stderr contains '1/1 passed'."""
    corpus_file = tmp_path / "corpus.json"
    corpus_file.write_text(json.dumps([{"id": "x"}]))
    token_file = tmp_path / "token.txt"
    token_file.write_text("tok123")

    captured_token: list[str] = []
    worker_cls = corpus_eval.RemoteWorker
    reader_cls = corpus_eval.WorkerReader
    run_fn = corpus_eval.run

    corpus_eval.RemoteWorker = lambda lock, token: (captured_token.append(token), object())[1]
    corpus_eval.WorkerReader = lambda worker: (captured_token.append(worker), object())[1]
    corpus_eval.run = lambda model, corpus: [{"id": "x", "reading": {}, "problems": []}]

    try:
        result = corpus_eval.main(["--corpus", str(corpus_file), "--token-file", str(token_file)])
        assert result == 0
        out, err = capsys.readouterr()
        report = json.loads(out)
        assert report["failed"] == []
        assert "1/1 passed" in err
        assert "tok123" in captured_token
    finally:
        corpus_eval.RemoteWorker = worker_cls
        corpus_eval.WorkerReader = reader_cls
        corpus_eval.run = run_fn


def test_main_failure(tmp_path: Path, capsys: object) -> None:
    """Main returns 1 and lists 'x' in failed when the result has problems."""
    corpus_file = tmp_path / "corpus.json"
    corpus_file.write_text(json.dumps([{"id": "x"}]))
    token_file = tmp_path / "token.txt"
    token_file.write_text("tok123")

    captured_token: list[str] = []
    worker_cls = corpus_eval.RemoteWorker
    reader_cls = corpus_eval.WorkerReader
    run_fn = corpus_eval.run

    corpus_eval.RemoteWorker = lambda lock, token: (captured_token.append(token), object())[1]
    corpus_eval.WorkerReader = lambda worker: (captured_token.append(worker), object())[1]
    corpus_eval.run = lambda model, corpus: [{"id": "x", "reading": {}, "problems": ["bad"]}]

    try:
        result = corpus_eval.main(["--corpus", str(corpus_file), "--token-file", str(token_file)])
        assert result == 1
        out, _ = capsys.readouterr()
        report = json.loads(out)
        assert "x" in report["failed"]
    finally:
        corpus_eval.RemoteWorker = worker_cls
        corpus_eval.WorkerReader = reader_cls
        corpus_eval.run = run_fn
