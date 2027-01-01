"""Readings the watchdog takes on the Mac every tick (spec 12.4, 8.11).

Each reader is a small function over a macOS command, so tests pass fixed readings instead. A
reader that cannot tell answers ``unknown`` or None rather than guessing; the watchdog then
leaves that mode alone. The thermal source is a [CHECK] item on macOS 27 (8.11.4): ``pmset -g
therm`` is read here, and R-50 records which source the install found reliable.
"""

import os
import re
import shutil
import socket
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from aiplatform.operations.mini_usage import HostSample

DATA = Path("/Volumes/Data")
PRESSURE_LEVELS = {1: "normal", 2: "warning", 4: "critical"}
"""``kern.memorystatus_vm_pressure_level`` values."""
INTERNET_CHECK_HOSTS = (("1.1.1.1", 443), ("8.8.8.8", 443))


@dataclass(frozen=True)
class Drive:
    """Used space on one drive."""

    id: str
    name: str
    used_pct: float
    free_gb: float
    size_gb: float


@dataclass(frozen=True)
class Readings:
    """One tick's view of the host."""

    memory: str = "normal"
    swap_gb: float = 0.0
    thermal: str = "unknown"
    drives: tuple[Drive, ...] = ()
    owner_session: bool | None = None
    drive_mounted: bool | None = None
    colima_up: bool | None = None
    gate_up: bool | None = None
    internet_up: bool | None = None
    extra: dict[str, str] = field(default_factory=dict)
    hardware: HostSample | None = None


def _run(*command: str) -> str:
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout


def memory_level() -> str:
    """normal, warning or critical, from the kernel's memory-pressure level."""
    text = _run("/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level").strip()
    return PRESSURE_LEVELS.get(int(text), "unknown") if text.isdigit() else "unknown"


def swap_gb() -> float:
    """Swap in use, in GB, from ``vm.swapusage``."""
    match = re.search(r"used = ([\d.]+)M", _run("/usr/sbin/sysctl", "-n", "vm.swapusage"))
    return round(float(match.group(1)) / 1024, 1) if match else 0.0


def thermal_state() -> str:
    """nominal, fair, serious or critical from ``pmset -g therm``; unknown when it doesn't say."""
    text = _run("/usr/bin/pmset", "-g", "therm").lower()
    match = re.search(r"thermal (?:warning|pressure) level[^:]*:\s*(\w+)", text)
    if match and match.group(1) in ("nominal", "fair", "serious", "critical"):
        return match.group(1)
    if "no thermal warning level has been recorded" in text:
        return "nominal"
    return "unknown"


def drive_use(drive_id: str, name: str, path: Path) -> Drive | None:
    """Used space on the volume holding ``path``; None when it is not there."""
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return None
    gb = 1024**3
    return Drive(
        id=drive_id,
        name=name,
        used_pct=round(100 * usage.used / usage.total, 1),
        free_gb=round(usage.free / gb, 1),
        size_gb=round(usage.total / gb, 1),
    )


def owner_session(owner: str) -> bool:
    """Whether ``owner`` is the user at the console (12.3, "No Owner session")."""
    try:
        return Path("/dev/console").owner() == owner
    except (OSError, KeyError):
        return False


def socket_answers(path: Path) -> bool:
    """Whether a Unix socket accepts a connection."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
        probe.settimeout(2)
        try:
            probe.connect(str(path))
        except OSError:
            return False
    return True


def internet_up() -> bool:
    """Whether any internet check host accepts a TCP connection within 3 seconds."""
    for host, port in INTERNET_CHECK_HOSTS:
        try:
            with socket.create_connection((host, port), timeout=3):
                return True
        except OSError:
            continue
    return False


def read_all(owner: str, gate_socket: Path, docker_socket: Path) -> Readings:
    """Every reading the watchdog acts on, taken now."""
    drives = [drive_use("internal", "Internal SSD", Path("/"))]
    mounted = os.path.ismount(DATA)
    if mounted:
        drives.append(drive_use("data", "Working drive", DATA))
    return Readings(
        memory=memory_level(),
        swap_gb=swap_gb(),
        thermal=thermal_state(),
        drives=tuple(d for d in drives if d is not None),
        owner_session=owner_session(owner),
        drive_mounted=mounted,
        colima_up=socket_answers(docker_socket) if owner_session(owner) else None,
        gate_up=socket_answers(gate_socket),
        internet_up=internet_up(),
    )
