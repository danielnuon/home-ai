"""The tool server: identify the caller, decide, audit, then carry out the call (spec C2, 10.4).

Agents never touch the filesystem, Git or containers directly; every tool call comes here with a
bearer token the pipeline engine registered for the agent's session. The server looks up the
identity, asks the policy engine, records the call with its arguments (secrets masked) and the
result status in the audit log, and only then runs the handler. Phase 3 carries out the file
tools and ``exec.run``; the other tools in the catalog are answered ``not_built`` until their
phase adds them, after the same policy check.

The transport is MCP's JSON-RPC (``tools/list`` and ``tools/call``) over HTTP POST on
127.0.0.1:8403 (5.4).
"""

import json
import os
import re
import secrets
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from aiplatform import ipc
from aiplatform.audit_logger.client import AuditSink
from aiplatform.isolation.paths import contain, open_inside
from aiplatform.policy import Policy
from aiplatform.tool_server.containers import ContainerRunner, Mount, RunSpec, git_guard_mounts
from aiplatform.tool_server.identity import PROFILES, Identity
from aiplatform.tool_server.lanes import lane_for
from aiplatform.tool_server.policy_engine import PolicyEngine, Verdict
from aiplatform.tool_server.records_tools import RecordTools
from aiplatform.tool_server.vault_tools import VaultTools

type Handler = Callable[[Identity, dict[str, Any]], dict[str, Any]]

SHOWN_ONCE_BUILT = frozenset({"web.lookup", "chats.search", "calc.run"})
"""Tools left off the list until something carries them out, so no model is offered a dead one."""
UNLOGGED_ARGS = frozenset({"web.lookup", "chats.search", "calc.run"})
"""Tools whose arguments can hold private words or amounts, so the audit log gets none."""

MAX_READ_BYTES = 1024 * 1024
MAX_LIST = 1000
SECRET_ARG = re.compile(r"(token|secret|password|key|auth)", re.IGNORECASE)


class ToolError(RuntimeError):
    """A handler could not carry out an allowed call; the message goes back to the agent."""


def mask(args: dict[str, Any]) -> dict[str, Any]:
    """Arguments with secret-looking values replaced, for the audit log (10.10)."""
    masked: dict[str, Any] = {}
    for key, value in args.items():
        if SECRET_ARG.search(key) or (isinstance(value, str) and value.startswith("secret://")):
            masked[key] = "***"
        elif isinstance(value, str) and len(value) > 200:
            masked[key] = value[:200] + "…"
        else:
            masked[key] = value
    return masked


class Sessions:
    """Bearer tokens the pipeline engine registered, mapped to identities."""

    def __init__(self) -> None:
        """Start with none."""
        self._by_token: dict[str, Identity] = {}
        self._lock = threading.Lock()

    def register(self, identity: Identity) -> str:
        """A new token for ``identity``."""
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._by_token[token] = identity
        return token

    def end(self, token: str) -> None:
        """Forget a token."""
        with self._lock:
            self._by_token.pop(token, None)

    def lookup(self, token: str) -> Identity | None:
        """The identity for a token, or None."""
        with self._lock:
            return self._by_token.get(token)


@dataclass
class EgressTokens:
    """Asks the egress proxy's control socket for per-container tokens."""

    socket_path: Path

    def issue(self, profile: str, task: str, ttl_seconds: int = 3600) -> str:
        """A token for ``profile``; raises ``ToolError`` when refused."""
        answer = ipc.call(
            self.socket_path,
            {"op": "issue", "profile": profile, "task": task, "ttl_seconds": ttl_seconds},
        )
        if not answer.get("ok"):
            msg = f"egress proxy refused a {profile} token: {answer.get('error')}"
            raise ToolError(msg)
        return str(answer["token"])

    def revoke(self, token: str) -> None:
        """Withdraw a token."""
        ipc.call(self.socket_path, {"op": "revoke", "token": token})


class ToolServer:
    """Decides and carries out tool calls."""

    def __init__(  # noqa: PLR0913 - the adapters are independently optional keyword arguments
        self,
        *,
        policy: Policy,
        audit: AuditSink,
        runner: ContainerRunner | None = None,
        egress: EgressTokens | None = None,
        records: RecordTools | None = None,
        vault: VaultTools | None = None,
    ) -> None:
        """Enforce ``policy`` and carry out calls with the given helpers.

        Args:
            policy: The ceiling.
            audit: Where every call is recorded.
            runner: Runs ``exec.run`` containers.
            egress: Issues network tokens.
            records: The personal-store tools, when given (decision 233).
            vault: The vault note tools, when given (spec v2 7.1).
        """
        self.policy = policy
        self.engine = PolicyEngine(policy)
        self.audit = audit
        self.runner = runner
        self.egress = egress
        self.handlers: dict[str, Handler] = {
            "fs.read": self._fs_read,
            "fs.list": self._fs_list,
            "fs.write": self._fs_write,
            "exec.run": self._exec_run,
        }
        if records is not None:
            self.handlers.update(records.handlers())
        if vault is not None:
            self.handlers.update(vault.handlers())

    def tools_for(self, who: Identity) -> list[str]:
        """The tools the caller may name (``tools/list``)."""
        profile = PROFILES.get(who.profile)
        if profile is None:
            return []
        names = profile.tools & self.policy.tools
        if who.tools is not None:
            names &= who.tools
        return sorted(
            name
            for name in names
            if (name not in SHOWN_ONCE_BUILT or name in self.handlers)
            and (not name.startswith("notes.") or (who.tools is not None and name in self.handlers))
        )

    def call(self, who: Identity, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        """Decide, audit and carry out one call.

        Args:
            who: The caller.
            tool: The tool name.
            args: Its arguments.

        Returns:
            ``{"status": ...}`` with the result or the reason.
        """
        decision = self.engine.decide(who, tool, args)
        # Even a refused query or file name can contain sensitive text. Neither
        # the arguments nor a refusal quoting the principal belong in the audit.
        vault = tool.startswith("notes.")
        record = {
            "event": "tool.call",
            "agent": who.agent,
            "task": who.task,
            "tool": tool,
            "args_masked": {} if vault or tool in UNLOGGED_ARGS else mask(args),
            "verdict": decision.verdict.value,
            "reason": "vault policy" if vault else decision.reason,
        }
        if decision.verdict is Verdict.DENY:
            self.audit.emit(record | {"status": "denied"})
            return {"status": "denied", "reason": decision.reason}
        if decision.verdict is Verdict.ASK:
            self.audit.emit(record | {"status": "needs_approval"})
            return {"status": "needs_approval", "reason": decision.reason}
        handler = self.handlers.get(tool)
        if handler is None:
            self.audit.emit(record | {"status": "not_built"})
            return {"status": "not_built", "reason": f"{tool} arrives in a later phase"}
        try:
            result = handler(who, args)
        except (ToolError, OSError, ValueError, sqlite3.Error) as exc:
            self.audit.emit(record | {"status": "error"})
            return {"status": "error", "reason": str(exc)}
        self.audit.emit(record | {"status": "ok"})
        return {"status": "ok", "result": result}

    @staticmethod
    def _path(who: Identity, args: dict[str, Any]) -> Path:
        return contain(Path(who.workspace), str(args.get("path", ".")))

    def _fs_read(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        fd = open_inside(Path(who.workspace), str(args.get("path", ".")), os.O_RDONLY)
        with os.fdopen(fd, "rb") as file:
            if os.fstat(file.fileno()).st_size > MAX_READ_BYTES:
                msg = f"file is larger than {MAX_READ_BYTES} bytes"
                raise ToolError(msg)
            return {"text": file.read(MAX_READ_BYTES).decode(errors="replace")}

    def _fs_list(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        path = self._path(who, args)
        names = sorted(p.name + ("/" if p.is_dir() else "") for p in path.iterdir())
        return {"entries": names[:MAX_LIST], "truncated": len(names) > MAX_LIST}

    def _fs_write(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        path = self._path(who, args)
        if path.is_symlink():
            msg = "writing through a link is refused"
            raise ToolError(msg)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = str(args.get("text", "")).encode()
        fd = open_inside(Path(who.workspace), path, os.O_WRONLY | os.O_CREAT)
        with os.fdopen(fd, "wb") as file:
            file.truncate(0)
            file.write(data)
        return {"bytes": len(data)}

    def _exec_run(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        if self.runner is None:
            msg = "containers are not available"
            raise ToolError(msg)
        network = str(args.get("network", "none"))
        token = None
        if network != "none":
            if self.egress is None:
                msg = "the egress proxy is not available"
                raise ToolError(msg)
            token = self.egress.issue(network, who.task)
        worktree = Path(who.workspace)
        spec = RunSpec(
            name=f"aip-{who.task or who.agent}-{secrets.token_hex(3)}".lower(),
            image=str(args["image"]),
            command=[str(part) for part in args.get("command", [])],
            cls=str(args["class"]),
            lane=lane_for(str(args["class"]), pipeline=who.extra.get("pipeline", "")),
            mounts=[Mount(worktree, "/work"), *git_guard_mounts(worktree)],
            proxy_token=token,
        )
        first = who.owner or who.interactive
        try:
            result = self.runner.run(spec, first=first)
        finally:
            if token and self.egress is not None:
                self.egress.revoke(token)
        return {
            "exit_code": result.exit_code,
            "stdout": result.stdout.decode(errors="replace")[-MAX_READ_BYTES:],
            "stderr": result.stderr.decode(errors="replace")[-MAX_READ_BYTES:],
        }


def _rpc_error(rpc_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": code, "message": message}}


def handle_rpc(server: ToolServer, who: Identity | None, request: dict[str, Any]) -> dict[str, Any]:
    """Answer one MCP JSON-RPC request (``tools/list`` or ``tools/call``)."""
    rpc_id = request.get("id")
    if who is None:
        return _rpc_error(rpc_id, -32001, "unknown session token")
    method = request.get("method")
    if method == "tools/list":
        tools = [{"name": name} for name in server.tools_for(who)]
        return {"jsonrpc": "2.0", "id": rpc_id, "result": {"tools": tools}}
    if method == "tools/call":
        params = request.get("params") or {}
        outcome = server.call(who, str(params.get("name", "")), dict(params.get("arguments") or {}))
        content = [{"type": "text", "text": json.dumps(outcome)}]
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {"content": content, "isError": outcome["status"] != "ok"},
        }
    return _rpc_error(rpc_id, -32601, f"unknown method {method}")


class _Http(BaseHTTPRequestHandler):
    server: "ToolHttpServer"

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if self.path != "/mcp" or not 0 < length <= 4 * 1024 * 1024:
            self.send_error(404 if self.path != "/mcp" else 400)
            return
        token = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        try:
            request = json.loads(self.rfile.read(length))
        except ValueError:
            request = None
        if not isinstance(request, dict):
            answer = _rpc_error(None, -32700, "parse error")
        else:
            answer = handle_rpc(self.server.tools, self.server.sessions.lookup(token), request)
        body = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        """Silence the default access log: calls are recorded in the audit log instead."""


class ToolHttpServer(ThreadingHTTPServer):
    """The MCP endpoint on 127.0.0.1:8403."""

    daemon_threads = True

    def __init__(self, address: tuple[str, int], tools: ToolServer, sessions: Sessions) -> None:
        """Serve ``tools`` to callers registered in ``sessions``."""
        self.tools = tools
        self.sessions = sessions
        super().__init__(address, _Http)
