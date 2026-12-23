"""Tests for window_open and set_window in shim.py."""

import importlib.util
import json
import urllib.request
from pathlib import Path
from typing import Any

_SHIM_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "shim.py"
_SHIM_SPEC = importlib.util.spec_from_file_location("shim", _SHIM_PATH)
assert _SHIM_SPEC is not None and _SHIM_SPEC.loader is not None
shim_mod = importlib.util.module_from_spec(_SHIM_SPEC)
_SHIM_SPEC.loader.exec_module(shim_mod)


class FakeResp:
    """Minimal context-manager response for monkeypatching urlopen."""

    def __init__(self, data: bytes, status: int = 200) -> None:
        """Store the response body and status."""
        self._data = data
        self.status = status

    def read(self) -> bytes:
        """Return the response body."""
        return self._data

    def __enter__(self) -> "FakeResp":
        """Return self."""
        return self

    def __exit__(self, *args: Any) -> None:
        """Close the response."""
        pass


# ── window_open ──────────────────────────────────────────────────────


def test_window_open_mode_s_with_reviewer(monkeypatch, tmp_path: Path):
    """Mode S with a reviewer in loaded → True."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(json.dumps({"mode": "S", "loaded": ["model-a", "model-b"]}).encode())
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert shim_mod.window_open(["model-a"]) is True


def test_window_open_mode_s_without_reviewer(monkeypatch, tmp_path: Path):
    """Mode S but reviewer not in loaded → False."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(json.dumps({"mode": "S", "loaded": ["model-a"]}).encode())
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert shim_mod.window_open(["model-b"]) is False


def test_window_open_mode_l_with_reviewer(monkeypatch, tmp_path: Path):
    """Mode L → False even if reviewer is in loaded."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(json.dumps({"mode": "L", "loaded": ["model-a"]}).encode())
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert shim_mod.window_open(["model-a"]) is False


def test_window_open_invalid_json(monkeypatch, tmp_path: Path):
    """Invalid JSON → False."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(b"not json")
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert shim_mod.window_open(["model-a"]) is False


def test_window_open_oserror(monkeypatch, tmp_path: Path):
    """OSError → False."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert shim_mod.window_open(["model-a"]) is False


def test_window_open_missing_token_file(monkeypatch, tmp_path: Path):
    """Missing token file → False."""
    token_file = tmp_path / "nonexistent"
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)
    assert shim_mod.window_open(["model-a"]) is False


# ── set_window ───────────────────────────────────────────────────────


def test_set_window_270(monkeypatch, tmp_path: Path):
    """set_window(270) sends correct POST with body and timeout."""
    token_file = tmp_path / "token"
    token_file.write_text("  my-token  ")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    captured: dict[str, Any] = {}

    def fake_urlopen(req, **kwargs):
        nonlocal captured
        captured["url"] = req.full_url
        captured["method"] = req.get_method()
        captured["headers"] = dict(req.headers)
        captured["data"] = req.data
        captured["timeout"] = kwargs.get("timeout")
        return FakeResp(json.dumps({"ok": True}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    result = shim_mod.set_window(270)

    assert result is True
    assert captured["url"] == "http://127.0.0.1:8402/v1/mode"
    assert captured["method"] == "POST"
    assert captured["timeout"] == 300
    expected_body = json.dumps({"mode": "S", "family": "REVIEW", "minutes": 270}).encode()
    assert captured["data"] == expected_body
    assert captured["headers"]["Authorization"] == "Bearer my-token"
    ct = captured["headers"].get("Content-Type") or captured["headers"].get("Content-type")
    assert ct == "application/json"


def test_set_window_0(monkeypatch, tmp_path: Path):
    """set_window(0) sends mode L body."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    captured: dict[str, Any] = {}

    def fake_urlopen(req, **kwargs):
        nonlocal captured
        captured["url"] = req.full_url
        captured["method"] = req.get_method()
        captured["headers"] = dict(req.headers)
        captured["data"] = req.data
        captured["timeout"] = kwargs.get("timeout")
        return FakeResp(json.dumps({"ok": True}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    result = shim_mod.set_window(0)

    assert result is True
    assert captured["url"] == "http://127.0.0.1:8402/v1/mode"
    assert captured["method"] == "POST"
    assert captured["timeout"] == 300
    expected_body = json.dumps({"mode": "L"}).encode()
    assert captured["data"] == expected_body


def test_set_window_http_error_409(monkeypatch, tmp_path: Path):
    """HTTPError 409 → False."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    from email.message import Message

    def fake_urlopen(req, **kwargs):
        raise urllib.error.HTTPError(req.full_url, 409, "Conflict", Message(), None)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert shim_mod.set_window(270) is False


def test_set_window_oserror(monkeypatch, tmp_path: Path):
    """OSError → False."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert shim_mod.set_window(270) is False


def test_set_window_missing_token_file(monkeypatch, tmp_path: Path):
    """Missing token file → False."""
    token_file = tmp_path / "nonexistent"
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)
    assert shim_mod.set_window(270) is False


def test_window_open_loaded_not_list(monkeypatch, tmp_path: Path):
    """Loaded is a string, not a list → False."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(json.dumps({"mode": "S", "loaded": "model-a"}).encode())
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert shim_mod.window_open(["model-a"]) is False


def test_set_window_1_sends_correct_body(monkeypatch, tmp_path: Path):
    """set_window(1) sends exactly the expected body."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    captured: dict[str, Any] = {}

    def fake_urlopen(req, **kwargs):
        nonlocal captured
        captured["url"] = req.full_url
        captured["method"] = req.get_method()
        captured["headers"] = dict(req.headers)
        captured["data"] = req.data
        captured["timeout"] = kwargs.get("timeout")
        return FakeResp(json.dumps({"ok": True}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    result = shim_mod.set_window(1)

    assert result is True
    assert captured["url"] == "http://127.0.0.1:8402/v1/mode"
    assert captured["method"] == "POST"
    assert captured["timeout"] == 300
    expected_body = json.dumps({"mode": "S", "family": "REVIEW", "minutes": 1}).encode()
    assert captured["data"] == expected_body


def test_set_window_202_gives_false(monkeypatch, tmp_path: Path):
    """A 202 answer to set_window(5) gives False."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        return FakeResp(b"{}", status=202)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert shim_mod.set_window(5) is False


# ── loaded_models still works ────────────────────────────────────────


def test_loaded_models_still_works(monkeypatch, tmp_path: Path):
    """loaded_models still behaves as test_lr5_review_model.py says."""
    token_file = tmp_path / "token"
    token_file.write_text("my-token")
    monkeypatch.setattr(shim_mod, "WORKER_TOKEN", token_file)

    def fake_urlopen(req, **kwargs):
        resp = FakeResp(json.dumps({"loaded": ["model-a", "model-b"]}).encode())
        return resp

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert shim_mod.loaded_models() == ["model-a", "model-b"]
