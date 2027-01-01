"""Tests for vm_bytes from mini_sensors (spec hw5at)."""


def _import_vm_bytes():
    """Import vm_bytes inside a helper so collection succeeds."""
    from aiplatform.operations.mini_sensors import vm_bytes

    return vm_bytes


class TestVmBytesBasic:
    """Basic valid vm_stat parsing."""

    def test_normal_16k_pages(self) -> None:
        """(20+30+7)*16384 bytes is returned."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages active:  20.\n"
            "Pages inactive: 55.\n"
            "Pages wired down: 30.\n"
            "Pages occupied by compressor: 7.\n"
            "Pages stored in compressor: 400.\n"
        )
        assert vm_bytes(text, 1_000_000) == (20 + 30 + 7) * 16384

    def test_4096_byte_pages(self) -> None:
        """4096-byte page size is used correctly."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 4096 bytes)\n"
            "Pages active: 10.\n"
            "Pages wired down: 5.\n"
            "Pages occupied by compressor: 3.\n"
        )
        assert vm_bytes(text, 100_000) == (10 + 5 + 3) * 4096

    def test_zero_pages(self) -> None:
        """All zero pages returns 0 bytes."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages active: 0.\n"
            "Pages wired down: 0.\n"
            "Pages occupied by compressor: 0.\n"
        )
        assert vm_bytes(text, 100_000) == 0


class TestVmBytesWhitespace:
    """Whitespace variations in vm_stat lines."""

    def test_crlf_line_endings(self) -> None:
        """CRLF line endings are handled."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\r\n"
            "Pages active:  20.\r\n"
            "Pages wired down: 30.\r\n"
            "Pages occupied by compressor: 7.\r\n"
        )
        assert vm_bytes(text, 1_000_000) == (20 + 30 + 7) * 16384

    def test_different_whitespace_after_colon(self) -> None:
        """Extra spaces after colon are tolerated."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages active:     20.\n"
            "Pages wired down:   30.\n"
            "Pages occupied by compressor:    7.\n"
        )
        assert vm_bytes(text, 1_000_000) == (20 + 30 + 7) * 16384

    def test_reordered_data_rows(self) -> None:
        """Data rows in any order are parsed correctly."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages occupied by compressor: 7.\n"
            "Pages active:  20.\n"
            "Pages wired down: 30.\n"
        )
        assert vm_bytes(text, 1_000_000) == (20 + 30 + 7) * 16384


class TestVmBytesInvalid:
    """Cases that must return None."""

    def test_missing_required_row(self) -> None:
        """Missing Pages wired down gives None."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages active:  20.\n"
            "Pages occupied by compressor: 7.\n"
        )
        assert vm_bytes(text, 1_000_000) is None

    def test_repeated_required_row(self) -> None:
        """Repeated Pages active gives None."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages active:  20.\n"
            "Pages active:  25.\n"
            "Pages wired down: 30.\n"
            "Pages occupied by compressor: 7.\n"
        )
        assert vm_bytes(text, 1_000_000) is None

    def test_wrong_header(self) -> None:
        """Non-matching header gives None."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages active:  20.\n"
            "Pages wired down: 30.\n"
            "Pages occupied by compressor: 7.\n"
        )
        assert vm_bytes(text, 1_000_000) is None

    def test_unsupported_page_size(self) -> None:
        """Unsupported page size gives None."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 12345 bytes)\n"
            "Pages active:  20.\n"
            "Pages wired down: 30.\n"
            "Pages occupied by compressor: 7.\n"
        )
        assert vm_bytes(text, 1_000_000) is None

    def test_negative_count(self) -> None:
        """Negative page count gives None."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages active: -5.\n"
            "Pages wired down: 30.\n"
            "Pages occupied by compressor: 7.\n"
        )
        assert vm_bytes(text, 1_000_000) is None

    def test_no_final_dot_on_required(self) -> None:
        """Missing final dot on a required count gives None."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages active:  20\n"
            "Pages wired down: 30.\n"
            "Pages occupied by compressor: 7.\n"
        )
        assert vm_bytes(text, 1_000_000) is None

    def test_giant_digit_runs(self) -> None:
        """Giant digit runs give None."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages active:  " + "9" * 50 + ".\n"
            "Pages wired down: 30.\n"
            "Pages occupied by compressor: 7.\n"
        )
        assert vm_bytes(text, 1_000_000) is None

    def test_conflicting_page_sizes(self) -> None:
        """Conflicting page size declarations give None."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages active:  20.\n"
            "Mach Virtual Memory Statistics: (page size of 4096 bytes)\n"
            "Pages wired down: 30.\n"
            "Pages occupied by compressor: 7.\n"
        )
        assert vm_bytes(text, 1_000_000) is None

    def test_totals_below_estimated_usage(self) -> None:
        """Total bytes below estimated usage gives None."""
        vm_bytes = _import_vm_bytes()
        text = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages active:  1.\n"
            "Pages wired down: 1.\n"
            "Pages occupied by compressor: 1.\n"
        )
        # (1+1+1)*16384 = 49152, but total_bytes=1000 is below usage
        assert vm_bytes(text, 1000) is None
