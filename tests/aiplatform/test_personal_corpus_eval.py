"""Tests for WorkerReader.complete and main (spec 25.1)."""

import json
from pathlib import Path

import pytest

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


def run_main(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, problems: list[str]
) -> tuple[int, list[str]]:
    """Run ``main`` on a one-item corpus with the worker, reader and run faked."""
    corpus_file = tmp_path / "corpus.json"
    corpus_file.write_text(json.dumps([{"id": "x"}]))
    token_file = tmp_path / "token.txt"
    token_file.write_text("  tok123\n")
    tokens: list[str] = []
    monkeypatch.setattr(
        corpus_eval, "RemoteWorker", lambda lock, token: tokens.append(token) or object()
    )
    monkeypatch.setattr(corpus_eval, "WorkerReader", lambda worker: object())
    result = [{"id": "x", "reading": {}, "problems": problems}]
    monkeypatch.setattr(corpus_eval, "run", lambda model, corpus: result)
    code = corpus_eval.main(["--corpus", str(corpus_file), "--token-file", str(token_file)])
    return code, tokens


def test_main_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Main returns 0, stdout is JSON with failed == [], stderr contains '1/1 passed'."""
    code, _ = run_main(tmp_path, monkeypatch, [])
    out, err = capsys.readouterr()
    assert code == 0
    assert json.loads(out)["failed"] == []
    assert "1/1 passed" in err


def test_main_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Main returns 1 and lists 'x' in failed when the result has problems."""
    code, _ = run_main(tmp_path, monkeypatch, ["bad"])
    out, err = capsys.readouterr()
    assert code == 1
    assert json.loads(out)["failed"] == ["x"]
    assert "0/1 passed" in err


def test_main_strips_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Main passes the token file's text, stripped, to the worker client."""
    _, tokens = run_main(tmp_path, monkeypatch, [])
    assert tokens == ["tok123"]
