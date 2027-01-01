"""Isolated macOS boundary for the watchdog's read-only aggregate hardware sample.

Read the host CPU counters, never a process list. The only tools invoked are fixed system
binaries. Limit both output and elapsed time, discard diagnostic text and keep raw results out
of the status file. No shell, elevation, network or writable path is involved.
"""

import ctypes
import os
import selectors
import shutil
import subprocess
import sys
import time

from aiplatform.operations.mini_sensors import (
    REGISTRY_LIMIT,
    SAFE_INTEGER,
    TEXT_LIMIT,
    gpu_percent,
    swap_bytes,
    vm_bytes,
)
from aiplatform.operations.mini_usage import HostSample, Ticks

_GPU = ("/usr/sbin/ioreg", "-r", "-c", "AGXAccelerator", "-d", "1", "-a")
_VM = ("/usr/bin/vm_stat",)
_SWAP = ("/usr/sbin/sysctl", "-n", "vm.swapusage")
_HOST_CPU_LOAD_INFO = 3
_CPU_STATE_MAX = 4


def _cpu_ticks() -> Ticks | None:
    """Read host_cpu_load_info from libSystem and release the send right on all paths."""
    try:
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        lib.mach_host_self.argtypes = []
        lib.mach_host_self.restype = ctypes.c_uint32
        lib.mach_port_deallocate.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
        lib.mach_port_deallocate.restype = ctypes.c_int
        lib.host_statistics.argtypes = [
            ctypes.c_uint32,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.host_statistics.restype = ctypes.c_int
        task = ctypes.c_uint32.in_dll(lib, "mach_task_self_").value
        ticks = (ctypes.c_uint32 * _CPU_STATE_MAX)()
        count = ctypes.c_uint32(_CPU_STATE_MAX)
        host = lib.mach_host_self()
        if not host:
            return None
        try:
            code = lib.host_statistics(host, _HOST_CPU_LOAD_INFO, ticks, ctypes.byref(count))
            if code or count.value != _CPU_STATE_MAX:
                return None
            return ticks[0], ticks[1], ticks[2], ticks[3]
        finally:
            lib.mach_port_deallocate(task, host)
    except (OSError, AttributeError, ValueError, ctypes.ArgumentError):
        return None


def _bounded_output(proc: subprocess.Popen[bytes], limit: int, deadline: float) -> bytes:
    """Read one bounded response. The caller stops the utility on timeout or overflow."""
    if proc.stdout is None:
        return b""
    data = bytearray()
    with selectors.DefaultSelector() as reader:
        reader.register(proc.stdout, selectors.EVENT_READ)
        while len(data) <= limit:
            left = deadline - time.monotonic()
            if left <= 0 or not reader.select(left):
                return b""
            part = os.read(proc.stdout.fileno(), min(65536, limit + 1 - len(data)))
            if not part:
                code = proc.wait(timeout=max(0.0, deadline - time.monotonic()))
                return b"" if code else bytes(data)
            data.extend(part)
    return b""


def _collect(proc: subprocess.Popen[bytes], limit: int) -> bytes:
    """Stop failed or oversized probes before leaving the process context."""
    try:
        return _bounded_output(proc, limit, time.monotonic() + 1.0)
    finally:
        if proc.poll() is None:
            proc.kill()


def _output(command: tuple[str, ...]) -> bytes:
    """Run an allowlisted aggregate sensor in a fixed environment."""
    if command not in (_GPU, _VM, _SWAP):
        return b""
    limit = REGISTRY_LIMIT if command == _GPU else TEXT_LIMIT
    try:
        with subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            cwd="/",
            env={"LC_ALL": "C", "PATH": "/usr/bin:/usr/sbin:/bin:/sbin"},
        ) as proc:
            return _collect(proc, limit)
    except (OSError, ValueError, subprocess.SubprocessError):
        return b""


def _physical_memory() -> int | None:
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        size = os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError):
        return None
    if pages <= 0 or size <= 0 or pages * size > SAFE_INTEGER:
        return None
    return pages * size


def _storage() -> tuple[int | None, int | None]:
    try:
        drive = shutil.disk_usage("/")
    except OSError:
        return None, None
    if drive.total <= 0 or not 0 <= drive.free <= drive.total <= SAFE_INTEGER:
        return None, None
    return drive.free, drive.total


def sample_host() -> HostSample | None:
    """Read current aggregate counters, leaving each unavailable measurement unset.

    Returns:
        One sample for the operations monitor, or None on platforms without these sensors.
    """
    if sys.platform != "darwin":
        return None
    total = _physical_memory()
    free, capacity = _storage()
    used = vm_bytes(_output(_VM).decode("ascii", errors="replace"), total) if total else None
    return HostSample(
        ticks=_cpu_ticks(),
        core_count=os.cpu_count(),
        gpu_percent=gpu_percent(_output(_GPU)),
        memory_used_bytes=used,
        memory_total_bytes=total,
        swap_used_bytes=swap_bytes(_output(_SWAP).decode("ascii", errors="replace")),
        disk_free_bytes=free,
        disk_total_bytes=capacity,
    )
