"""Tests for sample_host with undecodable bytes in command output.

Two cases exercise that memory/swap parsers return None when their input
contains non-ASCII bytes, while the other parser still produces a valid
result from clean synthetic data.
"""

import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_PROD_PATH = (
    Path(__file__).resolve().parents[2] / "src" / "aiplatform" / "operations" / "mini_macos.py"
)


def _load_module(name: str, path: Path) -> types.ModuleType:
    """Load *path* as module *name* and return it."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _synthetic_sys(platform: str) -> SimpleNamespace:
    """Return a SimpleNamespace with *platform* as ``platform``."""
    return SimpleNamespace(platform=platform)


def _synthetic_os(cpu_count: int = 8) -> SimpleNamespace:
    """Return a SimpleNamespace mimicking ``os.cpu_count``."""
    return SimpleNamespace(cpu_count=lambda: cpu_count)


# ---------------------------------------------------------------------------
# Test: undecodable VM output, clean swap
# ---------------------------------------------------------------------------


class TestBadVMCleanSwap:
    """VM output carries non-ASCII bytes; swap is clean."""

    def test_memory_none_swap_5m(self, tmp_path: Path) -> None:
        """Non-ASCII in vm_stat forces memory_used_bytes None; swap stays 5 M."""
        mod = _load_module("mini_macos", _PROD_PATH)

        mac_sys = _synthetic_sys("darwin")
        mac_os = _synthetic_os()

        # Valid VM header + counts 1/2/3, then a non-ASCII byte after the last newline.
        vm_bytes_raw: bytes = (
            b"Mach Virtual Memory Statistics: (page size of 4096 bytes)\n"
            b"Pages active: 1.\n"
            b"Pages wired down: 2.\n"
            b"Pages occupied by compressor: 3.\n"
            b"\xff"
        )

        # Clean swap: used = 5 M
        swap_bytes_raw: bytes = b"total = 1.00M used = 5.00M free = 1.00M"

        outputs: dict[tuple[str, ...], bytes] = {
            mod._VM: vm_bytes_raw,
            mod._GPU: b"",
            mod._SWAP: swap_bytes_raw,
        }

        total_memory: int = 16 * 1024**3  # 16 GB (>= 65536)
        storage_free: int = 100 * 1024**3
        storage_total: int = 500 * 1024**3
        cpu_ticks: tuple[int, int, int, int] = (12, 34, 56, 78)

        with (
            patch.object(mod, "_output", side_effect=lambda cmd: outputs[cmd]),
            patch.object(mod, "_cpu_ticks") as mock_ticks,
            patch.object(mod, "_physical_memory") as mock_mem,
            patch.object(mod, "_storage") as mock_storage,
            patch.object(mod, "sys", mac_sys),
            patch.object(mod, "os", mac_os),
        ):
            mock_ticks.return_value = cpu_ticks
            mock_mem.return_value = total_memory
            mock_storage.return_value = (storage_free, storage_total)

            result = mod.sample_host()

        assert result is not None
        assert result.memory_used_bytes is None
        assert result.swap_used_bytes == 5242880
        assert result.memory_total_bytes == total_memory


# ---------------------------------------------------------------------------
# Test: clean VM output, undecodable swap
# ---------------------------------------------------------------------------


class TestCleanVMBadSwap:
    """VM output is clean; swap carries non-ASCII bytes."""

    def test_memory_24576_swap_none(self, tmp_path: Path) -> None:
        """Clean vm_stat yields 24576; non-ASCII in swap forces swap_used_bytes None."""
        mod = _load_module("mini_macos", _PROD_PATH)

        mac_sys = _synthetic_sys("darwin")
        mac_os = _synthetic_os()

        # Clean VM: page size 4096, counts 1/2/3 => (1+2+3)*4096 = 24576
        vm_bytes_raw: bytes = (
            b"Mach Virtual Memory Statistics: (page size of 4096 bytes)\n"
            b"Pages active: 1.\n"
            b"Pages wired down: 2.\n"
            b"Pages occupied by compressor: 3.\n"
        )

        # Swap with non-ASCII byte after a newline
        swap_bytes_raw: bytes = b"total = 1.00M used = 5.00M free = 1.00M\n\xff"

        outputs: dict[tuple[str, ...], bytes] = {
            mod._VM: vm_bytes_raw,
            mod._GPU: b"",
            mod._SWAP: swap_bytes_raw,
        }

        total_memory: int = 65536  # minimum allowed (>= 65536)
        storage_free: int = 100 * 1024**3
        storage_total: int = 500 * 1024**3
        cpu_ticks: tuple[int, int, int, int] = (12, 34, 56, 78)

        with (
            patch.object(mod, "_output", side_effect=lambda cmd: outputs[cmd]),
            patch.object(mod, "_cpu_ticks") as mock_ticks,
            patch.object(mod, "_physical_memory") as mock_mem,
            patch.object(mod, "_storage") as mock_storage,
            patch.object(mod, "sys", mac_sys),
            patch.object(mod, "os", mac_os),
        ):
            mock_ticks.return_value = cpu_ticks
            mock_mem.return_value = total_memory
            mock_storage.return_value = (storage_free, storage_total)

            result = mod.sample_host()

        assert result is not None
        assert result.memory_used_bytes == 24576
        assert result.swap_used_bytes is None
        assert result.memory_total_bytes == total_memory
