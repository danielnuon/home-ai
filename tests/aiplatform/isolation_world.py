"""Test helpers for Phase 3: the policy template, a data root, and a stand-in Docker engine."""

import json
import socketserver
import threading
from pathlib import Path
from typing import Any

from aiplatform.docker_api_proxy.proxy import read_request
from aiplatform.policy import Policy, load_policy

POLICY_TEMPLATE = Path(__file__).resolve().parents[2] / "config" / "policy.yaml"


def template_policy() -> Policy:
    """The policy template shipped in ``config/policy.yaml``."""
    return load_policy(POLICY_TEMPLATE)


def _frame(stream: int, data: bytes) -> bytes:
    return bytes([stream, 0, 0, 0]) + len(data).to_bytes(4, "big") + data


class FakeDocker(socketserver.ThreadingUnixStreamServer):
    """A Docker engine stand-in that records requests and keeps created containers' labels."""

    daemon_threads = True

    def __init__(self, path: Path) -> None:
        """Listen on ``path``."""
        self.requests: list[tuple[str, str, dict[str, Any]]] = []
        self.containers: dict[str, dict[str, Any]] = {}
        self.unmanaged = {"colima-internal": {"Config": {"Labels": {}}}}
        super().__init__(str(path), _FakeHandler)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def answer(self, method: str, target: str, body: dict[str, Any]) -> tuple[int, bytes]:
        """The engine's response to one request."""
        path = target.split("?")[0].removeprefix("/v1.43")
        self.requests.append((method, path, body))
        if method == "POST" and path == "/containers/create":
            name = target.split("name=")[1] if "name=" in target else f"c{len(self.containers)}"
            self.containers[name] = {"Config": {"Labels": body.get("Labels", {})}, "Body": body}
            return 201, json.dumps({"Id": name}).encode()
        name = path.split("/")[2] if path.startswith("/containers/") else ""
        known = self.containers.get(name) or self.unmanaged.get(name)
        if path.endswith("/json") and path.startswith("/containers/"):
            return (200, json.dumps(known).encode()) if known else (404, b'{"message":"no such"}')
        if path.endswith("/wait"):
            return 200, b'{"StatusCode": 0}'
        if path.endswith("/logs"):
            return 200, _frame(1, b"hello\n") + _frame(2, b"warn\n")
        if method == "DELETE":
            self.containers.pop(name, None)
            return 204, b""
        return 200, b"{}"


class _FakeHandler(socketserver.StreamRequestHandler):
    server: FakeDocker

    def handle(self) -> None:
        request = read_request(self.rfile)
        body = json.loads(request.body) if request.body else {}
        status, data = self.server.answer(request.method, request.target, body)
        head = f"HTTP/1.1 {status} X\r\nContent-Length: {len(data)}\r\nConnection: close\r\n\r\n"
        self.wfile.write(head.encode() + data)
