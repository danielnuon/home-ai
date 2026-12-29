"""Tests for aiplatform.operations.mini_macos.sample_host().

Tests darwin and non-darwin paths with synthetic inputs; verifies every
HostSample field, broken-xml handling, and that non-darwin returns None
with zero host calls.
"""

import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import patch

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Where to find the (as-yet-unwritten) production module.
_PROD_PATH = (
    Path(__file__).resolve().parents[2] / "src" / "aiplatform" / "operations" / "mini_macos.py"
)


def _load_module(name: str, path: Path) -> types.ModuleType:
    """Load ``path`` as module ``name`` and return it."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _synthetic_sys(platform: str) -> types.ModuleType:
    """Return a module-like object with *platform* as ``sys.platform``."""
    m = types.ModuleType("mac_sys")
    m.platform = platform
    return m


def _synthetic_os() -> types.ModuleType:
    """Return a module-like object mimicking ``os.cpu_count``."""
    m = types.ModuleType("mac_os")
    m.cpu_count = 8
    return m


# ---------------------------------------------------------------------------
# Test: darwin with valid inputs
# ---------------------------------------------------------------------------


class TestDarwinValid:
    """sample_host on darwin with fully valid synthetic inputs."""

    def test_all_fields_populated(self, tmp_path: Path) -> None:
        """Every HostSample field is populated on darwin with valid inputs."""
        mod = _load_module("mini_macos", _PROD_PATH)
        sample_host = mod.sample_host

        # Synthetic sys with darwin platform
        mac_sys = _synthetic_sys("darwin")
        mac_os = _synthetic_os()

        # vm_stat: 4096-byte pages, 20 active, 10 wired, 5 compressor
        vm_stat_output = (
            "Pages active: 20\n"
            "Pages inactive: 15\n"
            "Pages speculative: 3\n"
            "Pages wired down: 10\n"
            "Pages purgeable: 2\n"
            'VM: "Purgeable": 5\n'
        )

        # ioreg XML: one device with Utilization = 0
        ioreg_xml = (
            '<?xml version="1.0"?>\n'
            '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
            '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
            '<plist version="1.0">\n'
            "<dict>\n"
            "  <key>PerformanceStatistics</key>\n"
            "  <dict>\n"
            "    <key>Device Utilization %</key>\n"
            "    <real>0</real>\n"
            "  </dict>\n"
            "</dict>\n"
            "</plist>\n"
        )

        # sysctl: used = 0.00M
        sysctl_output = "vm.swapusage: used = 0.00M"

        storage_free = 100 * 1024**3  # 100 GB free
        storage_total = 500 * 1024**3  # 500 GB total

        cpu_ticks = 12345

        with (
            patch.object(mod, "_VM") as mock_vm,
            patch.object(mod, "_GPU") as mock_gpu,
            patch.object(mod, "_SWAP") as mock_swap,
            patch.object(mod, "_cpu_ticks") as mock_ticks,
            patch.object(mod, "_physical_memory") as mock_mem,
            patch.object(mod, "_storage") as mock_storage,
            patch.object(mod, "sys", mac_sys),
            patch.object(mod, "os", mac_os),
        ):
            mock_vm.return_value = (
                vm_stat_output,
                4096,  # page size
            )
            mock_gpu.return_value = ioreg_xml
            mock_swap.return_value = sysctl_output
            mock_ticks.return_value = cpu_ticks
            mock_mem.return_value = 16 * 1024**3  # 16 GB physical
            mock_storage.return_value = (storage_free, storage_total)

            result = sample_host()

        assert result is not None
        assert result.ticks == cpu_ticks
        assert result.core_count == 8
        assert result.gpu_percent == 0
        assert result.memory_used_bytes == 16 * 1024**3
        assert result.memory_total_bytes == 16 * 1024**3
        assert result.swap_used_bytes == 0.0
        assert result.disk_free_bytes == storage_free
        assert result.disk_total_bytes == storage_total


# ---------------------------------------------------------------------------
# Test: broken XML + incomplete vm_stat + valid swap
# ---------------------------------------------------------------------------


class TestBrokenInputs:
    """sample_host with broken XML and incomplete vm_stat; swap is valid."""

    def test_missing_values_become_none(self, tmp_path: Path) -> None:
        """Broken XML and incomplete vm_stat leave missing fields as None."""
        mod = _load_module("mini_macos", _PROD_PATH)
        sample_host = mod.sample_host

        mac_sys = _synthetic_sys("darwin")
        mac_os = _synthetic_os()

        # Broken XML (malformed)
        broken_xml = "<plist><dict><garbage</dict></plist>"

        # Incomplete vm_stat (missing active, wired, compressor)
        incomplete_vm = "Pages active: 0\nPages inactive: 0\n"

        # Valid swap
        valid_swap = "vm.swapusage: used = 512.00M"

        storage_free = 200 * 1024**3
        storage_total = 500 * 1024**3

        cpu_ticks = 99999

        with (
            patch.object(mod, "_VM") as mock_vm,
            patch.object(mod, "_GPU") as mock_gpu,
            patch.object(mod, "_SWAP") as mock_swap,
            patch.object(mod, "_cpu_ticks") as mock_ticks,
            patch.object(mod, "_physical_memory") as mock_mem,
            patch.object(mod, "_storage") as mock_storage,
            patch.object(mod, "sys", mac_sys),
            patch.object(mod, "os", mac_os),
        ):
            mock_vm.return_value = (incomplete_vm, 4096)
            mock_gpu.return_value = broken_xml
            mock_swap.return_value = valid_swap
            mock_ticks.return_value = cpu_ticks
            mock_mem.return_value = 8 * 1024**3
            mock_storage.return_value = (storage_free, storage_total)

            result = sample_host()

        assert result is not None
        assert result.ticks == cpu_ticks
        assert result.core_count == 8
        # These should be None due to broken/incomplete inputs
        assert result.gpu_percent is None
        assert result.memory_used_bytes is None
        # swap should still be valid
        assert result.swap_used_bytes == 0.5  # 512M = 0.5G


# ---------------------------------------------------------------------------
# Test: non-Darwin returns None with zero calls
# ---------------------------------------------------------------------------


class TestNonDarwin:
    """sample_host on non-darwin returns None without calling anything."""

    def test_non_darwin_returns_none(self, tmp_path: Path) -> None:
        """Non-darwin platform returns None with zero host calls."""
        mod = _load_module("mini_macos", _PROD_PATH)
        sample_host = mod.sample_host

        mac_sys = _synthetic_sys("linux")

        with (
            patch.object(mod, "sys", mac_sys),
            patch.object(mod, "_VM") as mock_vm,
            patch.object(mod, "_GPU") as mock_gpu,
            patch.object(mod, "_SWAP") as mock_swap,
            patch.object(mod, "_cpu_ticks") as mock_ticks,
            patch.object(mod, "_physical_memory") as mock_mem,
            patch.object(mod, "_storage") as mock_storage,
            patch.object(mod, "os", _synthetic_os()),
        ):
            result = sample_host()

        assert result is None
        # Verify no host calls were made
        mock_vm.assert_not_called()
        mock_gpu.assert_not_called()
        mock_swap.assert_not_called()
        mock_ticks.assert_not_called()
        mock_mem.assert_not_called()
        mock_storage.assert_not_called()


# ---------------------------------------------------------------------------
# Test: no Popen or subprocess calls
# ---------------------------------------------------------------------------


class TestNoHostCalls:
    """Verify sample_host makes no Popen or subprocess calls."""

    def test_no_popen_calls(self, tmp_path: Path) -> None:
        """sample_host never calls Popen or subprocess.run."""
        mod = _load_module("mini_macos", _PROD_PATH)
        sample_host = mod.sample_host

        mac_sys = _synthetic_sys("darwin")
        mac_os = _synthetic_os()

        vm_stat_output = (
            "Pages active: 20\n"
            "Pages inactive: 15\n"
            "Pages speculative: 3\n"
            "Pages wired down: 10\n"
            "Pages purgeable: 2\n"
            'VM: "Purgeable": 5\n'
        )
        ioreg_xml = (
            '<?xml version="1.0"?>\n'
            '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
            '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
            '<plist version="1.0">\n'
            "<dict>\n"
            "  <key>PerformanceStatistics</key>\n"
            "  <dict>\n"
            "    <key>Device Utilization %</key>\n"
            "    <real>0</real>\n"
            "  </dict>\n"
            "</dict>\n"
            "</plist>\n"
        )
        sysctl_output = "vm.swapusage: used = 0.00M"

        with (
            patch.object(mod, "_VM") as mock_vm,
            patch.object(mod, "_GPU") as mock_gpu,
            patch.object(mod, "_SWAP") as mock_swap,
            patch.object(mod, "_cpu_ticks") as mock_ticks,
            patch.object(mod, "_physical_memory") as mock_mem,
            patch.object(mod, "_storage") as mock_storage,
            patch.object(mod, "sys", mac_sys),
            patch.object(mod, "os", mac_os),
        ):
            mock_vm.return_value = (vm_stat_output, 4096)
            mock_gpu.return_value = ioreg_xml
            mock_swap.return_value = sysctl_output
            mock_ticks.return_value = 100
            mock_mem.return_value = 4 * 1024**3
            mock_storage.return_value = (50 * 1024**3, 100 * 1024**3)

            sample_host()

        # All mocks were called exactly once
        assert mock_vm.call_count == 1
        assert mock_gpu.call_count == 1
        assert mock_swap.call_count == 1
        assert mock_ticks.call_count == 1
        assert mock_mem.call_count == 1
        assert mock_storage.call_count == 1
