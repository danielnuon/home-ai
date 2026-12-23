"""Tests for the review model feature in worker_shim, shim, and run.py."""

import contextlib
import importlib.util
import json
import re
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

# ruff: noqa: E402
_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "worker_shim.py"
_SPEC = importlib.util.spec_from_file_location("worker_shim", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ws = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ws)

# ruff: noqa: E402
_SHIM_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "shim.py"
_SHIM_SPEC = importlib.util.spec_from_file_location("shim", _SHIM_PATH)
assert _SHIM_SPEC is not None and _SHIM_SPEC.loader is not None
shim_mod = importlib.util.module_from_spec(_SHIM_SPEC)
_SHIM_SPEC.loader.exec_module(shim_mod)

from aiplatform.inference.engine import Token
from aiplatform.inference.families import Family
from aiplatform.inference.ledger import CallRecord
from aiplatform.inference.worker import Priority


class FakeResp:
    """Minimal context-manager response for monkeypatching urlopen."""

    def __init__(self, data: bytes) -> None:
        """Store the response body."""
        self._data = data

    def read(self) -> bytes:
        """Return the response body."""
        return self._data

    def __enter__(self) -> "FakeResp":
        """Return self."""
        return self

    def __exit__(self, *args: Any) -> None:
        """Close the response."""
        pass


def record(stop_reason: str = "finished") -> CallRecord:
    """One ledger record with fixed counts."""
    return CallRecord(
        time="2026-12-04T00:00:00+00:00",
        model="m",
        family="CODE",
        role="local-coder",
        task_id=None,
        prompt_tokens=10,
        cached_tokens=0,
        prefill_tokens=10,
        reasoning_tokens=1,
        answer_tokens=5,
        prefill_ms=1.0,
        decode_ms=1.0,
        queue_wait_ms=0.0,
        streams=1,
        stop_reason=stop_reason,
        pool_mode="L",
    )


class FakeWorker:
    """Feeds scripted tokens to the call and returns one record."""

    def __init__(self, script: list[tuple[str, bool, int]], stop: str = "finished") -> None:
        """Store the script."""
        self.script = script
        self.stop = stop
        self.call: Any = None
        self.calls: list[Any] = []

    def run(self, call: Any) -> list[CallRecord]:
        """Execute the script and return a record."""
        self.call = call
        self.calls.append(call)
        for text, reasoning, attempt in self.script:
            call.on_token(Token(text, reasoning=reasoning), attempt)
        return [record(self.stop)]


# --- REVIEW_REASONING constant ---


def test_review_reasoning_constant():
    """REVIEW_REASONING is 2000, a third of the coder's 6000."""
    assert ws.REVIEW_REASONING == 2000


# --- to_call without a model ---


def test_to_call_without_review_model():
    """Without review_model, to_call returns a CODE call with REASONING_BUDGET."""
    body = {"messages": [{"role": "user", "content": "hi"}]}
    call = ws.to_call(body)
    assert call.family == Family.CODE
    assert call.model == ""
    assert call.reasoning_budget == ws.REASONING_BUDGET


# --- to_call with a review model ---


def test_to_call_with_review_model():
    """With review_model, to_call returns a REVIEW call with REVIEW_REASONING."""
    body = {"messages": [{"role": "user", "content": "hi"}]}
    call = ws.to_call(body, review_model="qwen3.6-27b")
    assert call.family == Family.REVIEW
    assert call.model == "qwen3.6-27b"
    assert call.reasoning_budget == ws.REVIEW_REASONING
    # Every other field equals the coder call's
    assert call.role == ws.ROLE
    assert call.priority == Priority.BATCH
    assert call.think is True
    assert call.task_id == ws.RUN_ID


# --- Shim with a review model sends REVIEW calls ---


def test_shim_with_review_model_sends_review_calls():
    """A Shim with a review model sends REVIEW calls to the worker."""
    key = "k" * 40
    worker = FakeWorker([("Answer.", False, 0)])
    shim = ws.Shim(worker, key, review_model="qwen3.6-27b")
    shim.complete({"messages": [{"role": "user", "content": "hi"}]})
    assert len(worker.calls) == 1
    call = worker.calls[0]
    assert call.family == Family.REVIEW
    assert call.model == "qwen3.6-27b"
    assert call.reasoning_budget == ws.REVIEW_REASONING


def test_shim_without_review_model_sends_code_calls():
    """A Shim without a review_model sends CODE calls."""
    key = "k" * 40
    worker = FakeWorker([("Answer.", False, 0)])
    shim = ws.Shim(worker, key)
    shim.complete({"messages": [{"role": "user", "content": "hi"}]})
    assert len(worker.calls) == 1
    call = worker.calls[0]
    assert call.family == Family.CODE
    assert call.model == ""
    assert call.reasoning_budget == ws.REASONING_BUDGET


# --- start_shim ---


def test_start_shim_no_review_model(monkeypatch):
    """start_shim without review_model does not add --review-model to the command."""
    token_file = Path("/tmp/test_token")
    token_file.write_text("fake-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)
    monkeypatch.setattr(shim_mod, "SHIM_PORT", 0)
    called_cmd = []

    def fake_popen(cmd, **kwargs):
        called_cmd.append(cmd)
        p = subprocess.Popen.__new__(subprocess.Popen)
        p.poll = lambda: None
        return p

    monkeypatch.setattr(subprocess, "Popen", fake_popen)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(b"{}")
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    log = Path("/tmp/test.log")
    log.write_text("")
    with contextlib.suppress(Exception):
        shim_mod.start_shim(log)
    assert len(called_cmd) == 1
    cmd = called_cmd[0]
    assert "--review-model" not in cmd


def test_start_shim_with_review_model(monkeypatch):
    """start_shim with review_model appends --review-model to the command."""
    token_file = Path("/tmp/test_token2")
    token_file.write_text("fake-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)
    monkeypatch.setattr(shim_mod, "SHIM_PORT", 0)
    called_cmd = []

    def fake_popen(cmd, **kwargs):
        called_cmd.append(cmd)
        p = subprocess.Popen.__new__(subprocess.Popen)
        p.poll = lambda: None
        return p

    monkeypatch.setattr(subprocess, "Popen", fake_popen)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(b"{}")
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    log = Path("/tmp/test.log")
    log.write_text("")
    with contextlib.suppress(Exception):
        shim_mod.start_shim(log, review_model="m")
    assert len(called_cmd) == 1
    cmd = called_cmd[0]
    assert cmd[-2:] == ["--review-model", "m"]


# --- loaded_models ---


def test_loaded_models_returns_names(monkeypatch, tmp_path: Path):
    """loaded_models returns the strings in the loaded list."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(json.dumps({"loaded": ["model-a", "model-b"]}).encode())
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    result = shim_mod.loaded_models()
    assert result == ["model-a", "model-b"]


def test_loaded_models_header_carries_stripped_token(monkeypatch, tmp_path: Path):
    """The header carries the stripped token."""
    token_file = tmp_path / "token"
    token_file.write_text("  my-token  ")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    captured_headers = {}

    def fake_urlopen(req, **kwargs):
        captured_headers["auth"] = req.get_header("Authorization")
        resp = FakeResp(json.dumps({"loaded": []}).encode())
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    shim_mod.loaded_models()
    assert captured_headers["auth"] == "Bearer my-token"


def test_loaded_models_drops_non_string_entries(monkeypatch, tmp_path: Path):
    """Non-string entries in loaded are dropped."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(json.dumps({"loaded": ["a", 1, None, "b"]}).encode())
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    result = shim_mod.loaded_models()
    assert result == ["a", "b"]


def test_loaded_models_missing_loaded_gives_empty(monkeypatch, tmp_path: Path):
    """Loaded missing gives []."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(json.dumps({"other": "data"}).encode())
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    assert shim_mod.loaded_models() == []


def test_loaded_models_not_a_list_gives_empty(monkeypatch, tmp_path: Path):
    """Loaded that is not a list gives []."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(json.dumps({"loaded": "string"}).encode())
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    assert shim_mod.loaded_models() == []


def test_loaded_models_json_list_instead_of_object_gives_empty(monkeypatch, tmp_path: Path):
    """A JSON list instead of an object gives []."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(json.dumps(["a", "b"]).encode())
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    assert shim_mod.loaded_models() == []


def test_loaded_models_invalid_json_gives_empty(monkeypatch, tmp_path: Path):
    """Invalid JSON gives []."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(b"not json")
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    assert shim_mod.loaded_models() == []


def test_loaded_models_oserror_gives_empty(monkeypatch, tmp_path: Path):
    """OSError gives []."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    assert shim_mod.loaded_models() == []


def test_loaded_models_missing_token_file_gives_empty(monkeypatch, tmp_path: Path):
    """A missing token file gives []."""
    token_file = tmp_path / "nonexistent"
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    assert shim_mod.loaded_models() == []


# --- run.py checks ---


def test_model_constant_unchanged():
    """MODEL in run.py is unchanged."""
    run_py = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "run.py"
    text = run_py.read_text()
    match = re.search(r'^MODEL = "([^"]+)"', text, re.MULTILINE)
    assert match is not None
    assert match.group(1) == "mlx-community/Qwen3.6-35B-A3B-OptiQ-4bit"


def test_review_model_or_model_appears_three_times():
    """args.review_model or MODEL appears three times in run.py."""
    run_py = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "run.py"
    text = run_py.read_text()
    count = text.count("args.review_model or MODEL")
    assert count == 3
