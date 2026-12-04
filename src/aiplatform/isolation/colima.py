"""The Colima VM's configuration (spec 22.11, 10.5, 8.11.2).

Colima mounts the user's home folder writable by default, which would hand every container the
Owner's files (10.5). The config is therefore rendered from code, not hand-edited: the mount list
is exactly ``work/`` and ``cache/`` under the data root, and ``check_config`` refuses a file that
lacks any rendered setting or mounts anything else, so drift is caught at install and by the
containment suite. Colima rewrites the file on every start with its full commented template,
reordered and reindented, so the check compares settings line by line, not the file's bytes.

The provision script runs inside the VM at every start. It creates the two lane slices with their
memory ceilings and CPU weights (8.11.2) and installs the egress guard: a container on the egress
network may reach only the egress proxy on the host, and nothing on the default bridge may leave
the VM at all (5.6, 10.5).
"""

from dataclasses import dataclass
from pathlib import Path

from aiplatform.isolation.paths import DataRoot
from aiplatform.policy import Policy

EGRESS_NETWORK = "aip-egress"
EGRESS_BRIDGE = "aip-egress0"
EGRESS_SUBNET = "172.30.0.0/24"
HOST_GATEWAY_IP = "192.168.5.2"
"""Lima's address for the host as seen from the VM [CHECK on the Mac: ``host.lima.internal``]."""

EGRESS_PORT = 8405
UNROUTABLE_DNS = "192.0.2.1"
"""TEST-NET-1. Proxied containers get it as their resolver so names cannot leak through DNS."""


def lane_slice(lane: str) -> str:
    """The systemd slice a lane's containers run under, passed as Docker's ``CgroupParent``."""
    return f"aip-{lane}.slice"


@dataclass(frozen=True)
class ColimaSettings:
    """What the rendering needs: the policy's VM and lanes, and the data root."""

    policy: Policy
    data_root: DataRoot
    disk_gb: int = 100


def _slice_unit(settings: ColimaSettings, lane_name: str) -> str:
    lane = settings.policy.lanes[lane_name]
    lines = [
        "[Unit]",
        f"Description=home-ai {lane_name} lane (spec 8.11.2)",
        "[Slice]",
        f"MemoryMax={lane.mem_mb}M",
        "MemorySwapMax=0",
        f"CPUWeight={lane.cpu_weight}",
    ]
    if lane.cpus_max is not None:
        lines.append(f"CPUQuota={lane.cpus_max * 100}%")
    return "\n".join(lines)


def provision_script(settings: ColimaSettings) -> str:
    """The shell script Colima runs as root inside the VM at every start."""
    units = []
    for lane in sorted(settings.policy.lanes):
        unit = _slice_unit(settings, lane)
        units.append(f"cat > /etc/systemd/system/{lane_slice(lane)} <<'UNIT'\n{unit}\nUNIT")
    guard = (
        "iptables -N AIP-GUARD 2>/dev/null || iptables -F AIP-GUARD\n"
        "iptables -A AIP-GUARD -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN\n"
        f"iptables -A AIP-GUARD -i {EGRESS_BRIDGE} -d {HOST_GATEWAY_IP} -p tcp"
        f" --dport {EGRESS_PORT} -j RETURN\n"
        f"iptables -A AIP-GUARD -i {EGRESS_BRIDGE} -j DROP\n"
        "iptables -A AIP-GUARD -i docker0 -j DROP\n"
        "iptables -N DOCKER-USER 2>/dev/null || true\n"
        "iptables -C DOCKER-USER -j AIP-GUARD 2>/dev/null || iptables -I DOCKER-USER 1 -j AIP-GUARD"
    )
    return "\n".join(
        [
            "set -eu",
            *units,
            "systemctl daemon-reload",
            *(f"systemctl start {lane_slice(lane)}" for lane in sorted(settings.policy.lanes)),
            guard,
        ]
    )


def render_config(settings: ColimaSettings) -> str:
    """The full ``colima.yaml`` (22.11), with the mount list replaced and the provision script."""
    policy = settings.policy
    root = settings.data_root
    script = "\n".join("        " + line for line in provision_script(settings).splitlines())
    return (
        "# Rendered by aiplatform.isolation.colima from policy.yaml (spec 22.11). Do not edit:\n"
        "# check_config refuses a missing setting or another mount. The default home-folder mount\n"
        "# MUST NOT be used.\n"
        "vmType: vz\n"
        "mountType: virtiofs\n"
        "arch: aarch64\n"
        "runtime: docker\n"
        f"cpu: {policy.vm_cpus}\n"
        f"memory: {policy.vm_mem_mb // 1024}\n"
        f"disk: {settings.disk_gb}\n"
        "mounts:\n"
        f"  - location: {root.work}\n"
        "    writable: true\n"
        f"  - location: {root.cache}\n"
        "    writable: true\n"
        "docker:\n"
        "  no-new-privileges: true\n"
        "  icc: false\n"
        "  userland-proxy: false\n"
        "provision:\n"
        "  - mode: system\n"
        "    script: |\n"
        f"{script}\n"
    )


def _setting_lines(text: str) -> dict[str, int]:
    """Each non-comment line with its indentation stripped, counted."""
    counts: dict[str, int] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            counts[stripped] = counts.get(stripped, 0) + 1
    return counts


def check_config(path: Path, settings: ColimaSettings) -> list[str]:
    """Problems with the installed config; an empty list means it matches the rendering.

    Args:
        path: The installed ``colima.yaml``.
        settings: What it should have been rendered from.

    Returns:
        One line per problem.
    """
    if not path.exists():
        return [f"{path} does not exist"]
    text = path.read_text()
    problems = []
    live = _setting_lines(text)
    for line in _setting_lines(render_config(settings)):
        if live.get(line, 0) == 0:
            problems.append(f"{path} lacks the rendered setting {line!r}; re-render it")
        else:
            live[line] -= 1
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("- location:") or stripped.startswith("location:"):
            location = stripped.split(":", 1)[1].strip()
            if location not in (str(settings.data_root.work), str(settings.data_root.cache)):
                problems.append(f"mount {location} is not work/ or cache/")
    if "mounts:" not in text:
        problems.append("no mounts key: Colima would mount the home folder writable")
    return problems
