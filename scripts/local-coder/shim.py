"""Shared constants and helpers for starting the worker shim.

This module is imported by both run.py (the coding agent) and task_queue.py
(the queue supervisor) so they share the same PLATFORM_PY, WORKER_TOKEN,
SHIM_PORT, worker_up, free_port and start_shim definitions.
"""

import json
import os
import secrets
import socket
import subprocess
import time
import urllib.request
from collections.abc import Collection
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PLATFORM_PY = "/opt/aiplatform/venv/bin/python"
WORKER_TOKEN = Path.home() / "Library" / "Application Support" / "aiplatform" / "worker.token"
SHIM_PORT = int(os.environ.get("LOCAL_CODER_SHIM_PORT", "0"))


def worker_up() -> bool:
    """True when the platform's MLX worker answers its health check on 127.0.0.1:8402."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:8402/health", timeout=2):
            return True
    except OSError:
        return False


def free_port() -> int:
    """A loopback port nothing is listening on now."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def start_shim(
    log: Path, review_model: str = "", *, quick: bool = False
) -> tuple[subprocess.Popen[bytes], str, int]:
    """Start ``worker_shim.py`` in front of the running MLX worker; returns it and its key.

    The worker already holds the resident model, so the agent's calls go to it, at batch
    priority, instead of to a second copy (decision 224). ``quick`` halves the coder's thinking
    per call; see ``worker_shim.QUICK_BUDGET``.
    """
    if not WORKER_TOKEN.is_file():
        raise RuntimeError(f"the MLX worker is up but its token is not at {WORKER_TOKEN}")
    key = secrets.token_urlsafe(32)
    port = SHIM_PORT or free_port()
    cmd = [PLATFORM_PY, "-I", str(HERE / "worker_shim.py"), "--port", str(port),
           "--token-file", str(WORKER_TOKEN)]  # fmt: skip
    if review_model:
        cmd.extend(["--review-model", review_model])
    if quick:
        cmd.append("--quick")
    env = {"PATH": os.environ.get("PATH", ""), "LOCAL_CODER_SHIM_KEY": key}
    proc = subprocess.Popen(cmd, env=env, stdout=log.open("w"), stderr=subprocess.STDOUT)
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/models", headers={"Authorization": f"Bearer {key}"}
    )
    for _ in range(30):
        try:
            with urllib.request.urlopen(request, timeout=2):
                return proc, key, port
        except OSError:
            if proc.poll() is not None:
                break
            time.sleep(1)
    proc.terminate()
    raise RuntimeError(f"the worker shim did not start; see {log}")


def _fetch_status() -> dict[str, Any] | None:
    """Return the parsed JSON from /v1/status or None on any error.

    Reads the token from ``WORKER_TOKEN``, sends a GET to the status endpoint,
    and returns the parsed dict.  Returns ``None`` on any error: missing token
    file, network failure, non-object reply, or invalid JSON.  Never prints or
    logs the token.
    """
    if not WORKER_TOKEN.is_file():
        return None
    try:
        token = WORKER_TOKEN.read_text().strip()
        req = urllib.request.Request(
            "http://127.0.0.1:8402/v1/status",
            headers={"Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(req, timeout=2) as resp:
            data = json.loads(resp.read())
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def loaded_models() -> list[str]:
    """Return the ``loaded`` list from the worker's status endpoint.

    Returns ``[]`` on any error: network failure, non-object reply, missing or
    non-list ``loaded``, or a missing token file.  Never prints or logs the token.
    """
    data = _fetch_status()
    if data is None:
        return []
    loaded = data.get("loaded")
    if not isinstance(loaded, list):
        return []
    return [item for item in loaded if isinstance(item, str)]


def window_open(reviewers: Collection[str]) -> bool:
    """True when /v1/status says ``mode: S`` and one of *reviewers* is in ``loaded``.

    Returns ``False`` on every error that ``loaded_models`` turns into ``[]``.
    """
    data = _fetch_status()
    if data is None:
        return False
    if data.get("mode") != "S":
        return False
    loaded = data.get("loaded")
    if not isinstance(loaded, list):
        return False
    return any(r in loaded for r in reviewers)


def set_window(minutes: int) -> bool:
    """Set the worker review window to *minutes* minutes.

    ``POST http://127.0.0.1:8402/v1/mode`` with the same ``Authorization``
    header and ``Content-Type: application/json``.  Above 0 minutes the body
    is ``{"mode": "S", "family": "REVIEW", "minutes": minutes}``, otherwise
    ``{"mode": "L"}``.  The timeout is 300 seconds.  True on a 200 answer;
    False on ``OSError`` (which covers ``urllib.error.HTTPError``) or
    ``ValueError``.  Never prints or logs the token.
    """
    if not WORKER_TOKEN.is_file():
        return False
    try:
        token = WORKER_TOKEN.read_text().strip()
        if minutes > 0:
            body = json.dumps({"mode": "S", "family": "REVIEW", "minutes": minutes}).encode()
        else:
            body = json.dumps({"mode": "L"}).encode()
        req = urllib.request.Request(
            "http://127.0.0.1:8402/v1/mode",
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=300) as resp:
            return bool(resp.status == 200)
    except (OSError, ValueError):
        return False
