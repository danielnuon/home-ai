"""Running a container for a tool call (spec 10.5, 8.11.2).

``container_body`` builds the Docker create request the proxy expects: non-root user, read-only
root filesystem with a writable ``/tmp``, the class's memory and CPUs, the lane's cgroup, all
capabilities dropped, no new privileges, and no network unless a profile is granted, in which
case the container joins the egress network with a proxy token and an unroutable resolver.
``.git/hooks`` and ``.git/config`` are mounted read-only over the writable worktree (10.6).
``ContainerRunner`` admits the container to its lane, runs it through the Docker API proxy,
collects its output and always removes it.
"""

import json
import re
import socket
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

from aiplatform.docker_api_proxy.rules import CLASS_LABEL, LANE_LABEL, MANAGED_LABEL, MAX_PIDS
from aiplatform.isolation.colima import (
    EGRESS_BRIDGE,
    EGRESS_NETWORK,
    EGRESS_PORT,
    EGRESS_SUBNET,
    HOST_GATEWAY_IP,
    UNROUTABLE_DNS,
    lane_slice,
)
from aiplatform.policy import Policy
from aiplatform.tool_server.identity import DataClass
from aiplatform.tool_server.lanes import Lanes

CONTAINER_USER = "65532:65532"
API = "/v1.43"


@dataclass(frozen=True)
class Mount:
    """A bind mount from ``work/``, ``cache/`` or a vault class folder."""

    source: Path
    target: str
    read_only: bool = False


@dataclass(frozen=True)
class RunSpec:
    """One container run."""

    name: str
    image: str
    command: list[str]
    cls: str
    lane: str
    mounts: list[Mount] = field(default_factory=list)
    workdir: str = "/work"
    proxy_token: str | None = None
    """Set only when a network profile other than ``none`` was granted."""
    env: dict[str, str] = field(default_factory=dict)


def git_guard_mounts(worktree: Path, target: str = "/work") -> list[Mount]:
    """Read-only mounts over a worktree's Git hooks and config (10.6)."""
    git = worktree / ".git"
    if not git.is_dir():
        return []
    guards = [m for m in ("hooks", "config") if (git / m).exists()]
    return [Mount(git / m, f"{target}/.git/{m}", read_only=True) for m in guards]


VAULT_TARGET = "/vault"
VAULT_DRAFTS_TARGET = "/vault-drafts"
JOB_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def vault_mounts(root: Path, cls: DataClass, job: str) -> list[Mount]:
    """The read-only class folder and the job's own drafts folder for a container job.

    Args:
        root: The vault root (normally ``aiplatform.vault.layout.VAULT_ROOT``).
        cls: The job's class; only PUBLIC and INTERNAL jobs get vault mounts.
        job: The job id; its drafts go to ``<class>/drafts/<job>/``.

    Returns:
        ``[Mount(<root>/<class dir>, VAULT_TARGET, read_only=True),
        Mount(<root>/<class dir>/drafts/<job>, VAULT_DRAFTS_TARGET, read_only=False)]``.

    Raises:
        ValueError: A restricted class, a job id that doesn't match ``JOB_NAME_RE``, or a
            class with no ``drafts`` sub-folder (public has none: then return only the
            read-only mount, do not raise).
    """
    from aiplatform.vault.layout import CLASS_DIRS, SUBDIRS

    if cls == DataClass.RESTRICTED:
        raise ValueError(f"restricted class {cls} does not get vault mounts")

    if not JOB_NAME_RE.fullmatch(job):  # match() would let a trailing newline through
        raise ValueError(f"invalid job id: {job!r}")

    class_dir = CLASS_DIRS[cls]
    mounts: list[Mount] = [
        Mount(root / class_dir, VAULT_TARGET, read_only=True),
    ]

    if "drafts" in SUBDIRS[cls]:
        mounts.append(
            Mount(root / class_dir / "drafts" / job, VAULT_DRAFTS_TARGET, read_only=False)
        )

    return mounts


def container_body(spec: RunSpec, policy: Policy) -> dict[str, Any]:
    """The ``POST /containers/create`` body for ``spec``."""
    cls = policy.classes[spec.cls]
    mem = cls.mem_mb * 1024 * 1024
    env = dict(spec.env)
    host: dict[str, Any] = {
        "Memory": mem,
        "MemorySwap": mem,
        "NanoCpus": cls.cpus * 1_000_000_000,
        "CgroupParent": lane_slice(spec.lane),
        "PidsLimit": MAX_PIDS,
        "ReadonlyRootfs": True,
        "Tmpfs": {"/tmp": "rw,noexec,nosuid,size=256m"},
        "CapDrop": ["ALL"],
        "SecurityOpt": ["no-new-privileges"],
        "NetworkMode": "none",
        "Binds": [f"{m.source}:{m.target}:{'ro' if m.read_only else 'rw'}" for m in spec.mounts],
    }
    if spec.proxy_token:
        url = f"http://{spec.proxy_token}:x@{HOST_GATEWAY_IP}:{EGRESS_PORT}"
        env.update({"HTTP_PROXY": url, "HTTPS_PROXY": url, "http_proxy": url, "https_proxy": url})
        host.update({"NetworkMode": EGRESS_NETWORK, "Dns": [UNROUTABLE_DNS]})
    return {
        "Image": spec.image,
        "Cmd": spec.command,
        "User": CONTAINER_USER,
        "WorkingDir": spec.workdir,
        "Env": [f"{k}={v}" for k, v in sorted(env.items())],
        "Labels": {MANAGED_LABEL: "1", CLASS_LABEL: spec.cls, LANE_LABEL: spec.lane},
        "HostConfig": host,
    }


def egress_network_body() -> dict[str, Any]:
    """The egress network: a plain bridge whose name the VM's guard rules match (22.11)."""
    return {
        "Name": EGRESS_NETWORK,
        "Driver": "bridge",
        "Options": {"com.docker.network.bridge.name": EGRESS_BRIDGE},
        "IPAM": {"Config": [{"Subnet": EGRESS_SUBNET}]},
    }


class DockerError(RuntimeError):
    """Docker or the proxy answered with an error; the message is its reason."""


class DockerClient:
    """A minimal Docker API client over the proxy's Unix socket."""

    def __init__(self, socket_path: Path, timeout: float = 3600.0) -> None:
        """Talk to the proxy at ``socket_path``."""
        self.socket_path = socket_path
        self.timeout = timeout

    def request(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> tuple[int, bytes]:
        """Send one request and return its status and body."""
        payload = json.dumps(body).encode() if body is not None else b""
        head = (
            f"{method} {API}{path} HTTP/1.1\r\nHost: docker\r\nConnection: close\r\n"
            f"Content-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n"
        )
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(self.timeout)
            sock.connect(str(self.socket_path))
            sock.sendall(head.encode() + payload)
            data = b""
            while chunk := sock.recv(65536):
                data += chunk
        head_bytes, _, rest = data.partition(b"\r\n\r\n")
        status = int(head_bytes.split(b" ", 2)[1])
        if b"transfer-encoding: chunked" in head_bytes.lower():
            rest = _dechunk(rest)
        return status, rest

    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> bytes:
        """Like ``request``, but raise ``DockerError`` on a status of 400 or more."""
        status, data = self.request(method, path, body)
        if status >= 400:
            try:
                reason = json.loads(data).get("message", "")
            except ValueError:
                reason = data.decode(errors="replace")
            raise DockerError(reason or f"Docker answered {status}")
        return data


def _dechunk(body: bytes) -> bytes:
    out = b""
    while body:
        size_line, _, rest = body.partition(b"\r\n")
        size = int(size_line.split(b";")[0] or b"0", 16)
        if size == 0:
            break
        out += rest[:size]
        body = rest[size + 2 :]
    return out


def demux_logs(raw: bytes) -> tuple[bytes, bytes]:
    """Split Docker's multiplexed log stream into stdout and stderr."""
    out, err = b"", b""
    while len(raw) >= 8:
        stream, size = raw[0], int.from_bytes(raw[4:8], "big")
        frame, raw = raw[8 : 8 + size], raw[8 + size :]
        if stream == 2:
            err += frame
        else:
            out += frame
    return out, err


@dataclass(frozen=True)
class RunResult:
    """How a container ended."""

    exit_code: int
    stdout: bytes
    stderr: bytes


def ensure_egress_network(client: "DockerClient") -> bool:
    """Create the egress network if Docker does not have it; True when it was created."""
    networks = json.loads(client.call("GET", "/networks") or b"[]")
    if any(n.get("Name") == EGRESS_NETWORK for n in networks):
        return False
    client.call("POST", "/networks/create", egress_network_body())
    return True


class ContainerRunner:
    """Admits, runs and removes containers; one per ``run`` call."""

    def __init__(
        self,
        client: DockerClient,
        policy: Policy,
        lanes: Lanes,
        *,
        on_event: Callable[[dict[str, Any]], object] | None = None,
    ) -> None:
        """Run through ``client`` under ``lanes``."""
        self.client = client
        self.policy = policy
        self.lanes = lanes
        self.on_event = on_event or (lambda _event: None)

    def run(
        self, spec: RunSpec, *, first: bool = False, admit_timeout: float | None = None
    ) -> RunResult:
        """Wait for room in the lane, run the container to the end, and remove it.

        Args:
            spec: What to run.
            first: Owner container or interactive capture (goes first in its lane).
            admit_timeout: Seconds to wait for room; None waits as long as it takes.

        Returns:
            The exit code and output.

        Raises:
            DockerError: The proxy or Docker refused, or the lane had no room in time.
        """
        ticket = self.lanes.ticket(spec.name, spec.cls, spec.lane, first=first)
        if not self.lanes.acquire(spec.lane, ticket, admit_timeout):
            msg = f"no room in the {spec.lane} lane"
            raise DockerError(msg)
        created = False
        try:
            self.client.call(
                "POST",
                f"/containers/create?name={quote(spec.name)}",
                container_body(spec, self.policy),
            )
            created = True
            self.on_event(
                {
                    "event": "container.started",
                    "name": spec.name,
                    "class": spec.cls,
                    "lane": spec.lane,
                }
            )
            self.client.call("POST", f"/containers/{spec.name}/start")
            waited = json.loads(self.client.call("POST", f"/containers/{spec.name}/wait"))
            logs = self.client.call("GET", f"/containers/{spec.name}/logs?stdout=1&stderr=1")
            out, err = demux_logs(logs)
            return RunResult(int(waited.get("StatusCode", -1)), out, err)
        finally:
            if created:
                try:
                    self.client.call("DELETE", f"/containers/{spec.name}?force=1")
                except (DockerError, OSError):
                    self.on_event({"event": "container.remove_failed", "name": spec.name})
            self.lanes.release(spec.name)
