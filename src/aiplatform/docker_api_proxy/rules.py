"""What the Docker API proxy lets through (spec 10.5, C13).

Deny by default: a request is forwarded only when its method and path match an entry in
``ENDPOINTS``, and a container is created only when ``check_create`` finds nothing wrong with its
body. Each refusal names its reason, which goes to the caller and to the audit log.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from aiplatform.isolation.colima import EGRESS_BRIDGE, EGRESS_NETWORK, UNROUTABLE_DNS, lane_slice
from aiplatform.isolation.paths import DataRoot, inside_any
from aiplatform.policy import Policy

MANAGED_LABEL = "aiplatform.managed"
CLASS_LABEL = "aiplatform.class"
LANE_LABEL = "aiplatform.lane"
MAX_PIDS = 1024

_VERSION = r"(?:/v1\.\d+)?"
_ID = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}"
_IMAGE = r"[A-Za-z0-9][A-Za-z0-9_./:@-]{0,255}"


class Kind(StrEnum):
    """How the proxy treats an allowed endpoint."""

    OPEN = "open"
    """Read-only and harmless: forwarded as is."""
    CREATE = "create"
    """Container creation: the body is checked by ``check_create``."""
    MANAGED = "managed"
    """Acts on one container: forwarded only if the proxy created it (``MANAGED_LABEL``)."""
    PULL = "pull"
    """Image pull: only for arm64."""
    NETWORK = "network"
    """Network creation: only the egress network, with fixed settings."""


@dataclass(frozen=True)
class Endpoint:
    """One allowed method and path pattern."""

    method: str
    pattern: re.Pattern[str]
    kind: Kind


def _ep(method: str, path: str, kind: Kind) -> Endpoint:
    return Endpoint(method, re.compile(f"^{_VERSION}{path}$"), kind)


ENDPOINTS = (
    _ep("GET", "/_ping", Kind.OPEN),
    _ep("HEAD", "/_ping", Kind.OPEN),
    _ep("GET", "/version", Kind.OPEN),
    _ep("GET", "/containers/json", Kind.OPEN),
    _ep("GET", "/images/json", Kind.OPEN),
    _ep("GET", f"/images/{_IMAGE}/json", Kind.OPEN),
    _ep("GET", "/networks", Kind.OPEN),
    _ep("POST", "/containers/create", Kind.CREATE),
    _ep("GET", f"/containers/(?P<id>{_ID})/json", Kind.MANAGED),
    _ep("GET", f"/containers/(?P<id>{_ID})/logs", Kind.MANAGED),
    _ep("POST", f"/containers/(?P<id>{_ID})/start", Kind.MANAGED),
    _ep("POST", f"/containers/(?P<id>{_ID})/wait", Kind.MANAGED),
    _ep("POST", f"/containers/(?P<id>{_ID})/kill", Kind.MANAGED),
    _ep("POST", f"/containers/(?P<id>{_ID})/stop", Kind.MANAGED),
    _ep("DELETE", f"/containers/(?P<id>{_ID})", Kind.MANAGED),
    _ep("POST", "/images/create", Kind.PULL),
    _ep("POST", "/networks/create", Kind.NETWORK),
)
"""Everything else (exec, attach, archive, build, commit, volumes, plugins, swarm) is refused."""


@dataclass(frozen=True)
class Match:
    """An allowed endpoint and, for one that acts on a container, its ID."""

    kind: Kind
    container_id: str | None = None


def match(method: str, path: str) -> Match | None:
    """The endpoint a request is for, or None when the proxy refuses it outright."""
    for endpoint in ENDPOINTS:
        found = endpoint.pattern.match(path)
        if endpoint.method == method and found:
            return Match(endpoint.kind, found.groupdict().get("id"))
    return None


_PLAIN_PATH = re.compile(r"^/[A-Za-z0-9_.:@/-]*$")


def plain_target(target: str) -> bool:
    """True for an origin-form target whose path Docker will read exactly as the proxy does.

    The proxy matches the path and forwards the raw target, so anything Docker might normalize
    differently (``..`` or ``.`` segments, ``//``, percent escapes, an absolute URL) is refused.
    """
    path = target.partition("?")[0]
    if not _PLAIN_PATH.match(path) or "//" in path:
        return False
    return all(segment not in (".", "..") for segment in path.split("/"))


def check_pull(query: dict[str, list[str]]) -> list[str]:
    """Problems with an image pull: it must name an image and be arm64 (10.5)."""
    problems = []
    if not query.get("fromImage"):
        problems.append("pull must name fromImage (no import from a URL or archive)")
    if query.get("fromSrc"):
        problems.append("import from a source is refused")
    platform = query.get("platform", ["linux/arm64"])[0] or "linux/arm64"
    if platform != "linux/arm64":
        problems.append("only linux/arm64 images are allowed")
    return problems


def check_network(body: dict[str, Any], subnet: str) -> list[str]:
    """Problems with a network creation: only the egress network, as a plain bridge."""
    expected_name = body.get("Name") == EGRESS_NETWORK
    configs = (body.get("IPAM") or {}).get("Config") or []
    problems = [] if expected_name else [f"only the {EGRESS_NETWORK} network may be created"]
    if body.get("Driver", "bridge") != "bridge":
        problems.append("network driver must be bridge")
    if body.get("Internal") or body.get("Attachable") or body.get("Ingress"):
        problems.append("network flags Internal, Attachable and Ingress are not used")
    bridge = (body.get("Options") or {}).get("com.docker.network.bridge.name")
    if bridge != EGRESS_BRIDGE:
        problems.append(
            f"the bridge must be named {EGRESS_BRIDGE}, which the VM's guard rules name"
        )
    if [c.get("Subnet") for c in configs] != [subnet]:
        problems.append(f"network subnet must be {subnet}")
    return problems


_HOST_NAMESPACE_KEYS = ("PidMode", "IpcMode", "UTSMode", "UsernsMode", "CgroupnsMode")
_SECURITY_OPTS = frozenset({"no-new-privileges", "no-new-privileges:true"})
"""The only SecurityOpt entries allowed: a custom seccomp or AppArmor profile could undo the
defaults (``seccomp={"defaultAction":"SCMP_ACT_ALLOW"}`` turns seccomp off)."""


def _is_root(user: str) -> bool:
    """True unless ``User`` is a numeric non-zero UID (and, if given, a numeric non-zero GID).

    Names are refused because the image's ``/etc/passwd`` decides what they map to, and Docker
    reads ``00`` as UID 0.
    """
    uid, _, gid = user.partition(":")
    ids = [uid, gid] if gid else [uid]
    return not all(part.isascii() and part.isdigit() and int(part) > 0 for part in ids)


def _check_privilege(host: dict[str, Any]) -> list[str]:
    problems = []
    if host.get("Privileged"):
        problems.append("privileged containers are refused")
    for key in _HOST_NAMESPACE_KEYS:
        value = str(host.get(key) or "")
        if value == "host" or value.startswith("container:"):
            problems.append(f"{key}={value} shares a namespace and is refused")
    if host.get("Devices") or host.get("DeviceRequests") or host.get("DeviceCgroupRules"):
        problems.append("device access is refused")
    if host.get("CapAdd"):
        problems.append("adding capabilities is refused")
    return problems + _check_security(host)


def _check_security(host: dict[str, Any]) -> list[str]:
    problems = []
    cap_drop = host.get("CapDrop") or []
    if not isinstance(cap_drop, list) or "ALL" not in cap_drop:
        problems.append("CapDrop must include ALL")
    security = host.get("SecurityOpt") or []
    if not isinstance(security, list) or not any(opt in _SECURITY_OPTS for opt in security):
        problems.append("SecurityOpt must include no-new-privileges")
    elif any(opt not in _SECURITY_OPTS for opt in security):
        problems.append("SecurityOpt may hold only no-new-privileges (no custom profiles)")
    if host.get("MaskedPaths") is not None or host.get("ReadonlyPaths") is not None:
        problems.append("MaskedPaths and ReadonlyPaths keep Docker's defaults")
    if host.get("Runtime") not in (None, "", "runc"):
        problems.append("only the runc runtime is allowed")
    if host.get("Sysctls") or host.get("OomKillDisable"):
        problems.append("sysctls and disabling the OOM killer are refused")
    return problems


def _check_network(host: dict[str, Any], config: dict[str, Any]) -> list[str]:
    mode = host.get("NetworkMode") or "default"
    if mode == "none":
        return []
    if mode != EGRESS_NETWORK:
        return [f"NetworkMode {mode} is refused: use none or {EGRESS_NETWORK}"]
    problems = []
    if host.get("Dns") != [UNROUTABLE_DNS]:
        problems.append(f"containers on {EGRESS_NETWORK} must use Dns [{UNROUTABLE_DNS}]")
    if host.get("ExtraHosts") or host.get("PortBindings") or host.get("PublishAllPorts"):
        problems.append("extra hosts and published ports are refused")
    if config.get("ExposedPorts"):
        problems.append("exposed ports are refused")
    return problems


def _bind_sources(host: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(source, destination, type) for every bind, mount and volume the body asks for."""
    found = []
    for bind in host.get("Binds") or []:
        parts = str(bind).split(":")
        found.append((parts[0], parts[1] if len(parts) > 1 else "", "bind"))
    for mount in host.get("Mounts") or []:
        found.append(
            (str(mount.get("Source", "")), str(mount.get("Target", "")), mount.get("Type", ""))
        )
    return found


def _check_mounts(host: dict[str, Any], data_root: DataRoot) -> list[str]:
    problems = []
    if host.get("VolumesFrom") or host.get("Links"):
        problems.append("VolumesFrom and Links are refused")
    roots = data_root.allowed_mount_roots()
    for source, target, kind in _bind_sources(host):
        if kind == "tmpfs":
            continue
        if kind != "bind" or not source.startswith("/"):
            problems.append(f"mount of type {kind or 'volume'} ({source}) is refused")
        elif not inside_any(source, roots):
            problems.append(f"mount source {source} is outside work/ and cache/")
        if "docker.sock" in target or "docker.sock" in source:
            problems.append("the Docker socket is never mounted into a container")
    return problems


def _check_limits(host: dict[str, Any], labels: dict[str, str], policy: Policy) -> list[str]:
    cls = policy.classes.get(labels.get(CLASS_LABEL, ""))
    lane = labels.get(LANE_LABEL, "")
    if cls is None or lane not in policy.lanes:
        return ["labels must name a container class and a lane from policy.yaml"]
    problems = []
    mem = cls.mem_mb * 1024 * 1024
    if host.get("Memory") != mem or host.get("MemorySwap") != mem:
        problems.append(f"Memory and MemorySwap must be the {cls.name} class's {cls.mem_mb}MB")
    if host.get("NanoCpus") != cls.cpus * 1_000_000_000:
        problems.append(f"NanoCpus must be the {cls.name} class's {cls.cpus} CPUs")
    if host.get("CgroupParent") != lane_slice(lane):
        problems.append(f"CgroupParent must be {lane_slice(lane)}")
    pids = host.get("PidsLimit") or 0
    if not 0 < pids <= MAX_PIDS:
        problems.append(f"PidsLimit must be between 1 and {MAX_PIDS}")
    return problems


def check_create(body: dict[str, Any], policy: Policy, data_root: DataRoot) -> list[str]:
    """Every problem with a container-creation body; empty means it may be created.

    Args:
        body: The ``POST /containers/create`` JSON body.
        policy: The loaded policy, for classes and lanes.
        data_root: Where ``work/`` and ``cache/`` are.

    Returns:
        One reason per problem.
    """
    host = body.get("HostConfig") or {}
    labels = body.get("Labels") or {}
    problems = _check_privilege(host)
    problems += _check_network(host, body)
    problems += _check_mounts(host, data_root)
    problems += _check_limits(host, labels, policy)
    if not host.get("ReadonlyRootfs"):
        problems.append("the root filesystem must be read-only")
    if _is_root(str(body.get("User") or "")):
        problems.append("User must be a numeric non-root UID[:GID], such as 65532:65532")
    if labels.get(MANAGED_LABEL) != "1":
        problems.append(f"label {MANAGED_LABEL}=1 is required")
    return problems
