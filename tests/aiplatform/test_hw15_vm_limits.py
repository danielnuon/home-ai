"""Tests for vm_bytes and swap_bytes length and boundary limits."""

from aiplatform.operations.mini_sensors import swap_bytes, vm_bytes

TEXT_LIMIT = 16 * 1024


class TestVmBytesLimits:
    """Verify vm_bytes rejects oversized or non-ASCII input."""

    def test_valid_4096_header_returns_24576(self) -> None:
        """Three counts 1+2+3 with 4096-byte pages = 24576 bytes."""
        text = (
            "Mach Virtual Memory Statistics: (page size of 4096 bytes)\n"
            "Pages active: 1.\n"
            "Pages wired down: 2.\n"
            "Pages occupied by compressor: 3."
        )
        assert vm_bytes(text, total_bytes=65536) == 24576

    def test_16384_chars_returns_24576(self) -> None:
        """Exactly TEXT_LIMIT chars with trailing whitespace stays valid."""
        text = (
            "Mach Virtual Memory Statistics: (page size of 4096 bytes)\n"
            "Pages active: 1.\n"
            "Pages wired down: 2.\n"
            "Pages occupied by compressor: 3."
        )
        suffix = "\n" + " " * (TEXT_LIMIT - len(text) - 1)
        full = text + suffix
        assert len(full) == TEXT_LIMIT
        assert vm_bytes(full, total_bytes=65536) == 24576

    def test_16385_chars_returns_none(self) -> None:
        """One char over TEXT_LIMIT is rejected."""
        text = (
            "Mach Virtual Memory Statistics: (page size of 4096 bytes)\n"
            "Pages active: 1.\n"
            "Pages wired down: 2.\n"
            "Pages occupied by compressor: 3."
        )
        suffix = "\n" + " " * (TEXT_LIMIT - len(text))
        full = text + suffix
        assert len(full) == TEXT_LIMIT + 1
        assert vm_bytes(full, total_bytes=65536) is None

    def test_non_ascii_suffix_returns_none(self) -> None:
        """Non-ASCII on an ignored line causes rejection."""
        text = (
            "Mach Virtual Memory Statistics: (page size of 4096 bytes)\n"
            "Pages active: 1.\n"
            "Pages wired down: 2.\n"
            "Pages occupied by compressor: 3."
        )
        non_ascii = "\nignored: \xff"
        full = text + non_ascii
        assert vm_bytes(full, total_bytes=65536) is None

    def test_short_valid_sample(self) -> None:
        """Minimal valid sample parses correctly."""
        text = (
            "Mach Virtual Memory Statistics: (page size of 4096 bytes)\n"
            "Pages active: 0.\n"
            "Pages wired down: 0.\n"
            "Pages occupied by compressor: 0."
        )
        assert vm_bytes(text, total_bytes=65536) == 0


class TestSwapBytesLimits:
    """Verify swap_bytes boundary and size handling."""

    def test_used_1m_padded(self) -> None:
        """'used = 1M ' padded with spaces returns 1048576."""
        text = "used = 1M " + " " * 100
        assert swap_bytes(text) == 1_048_576

    def test_used_1m_exactly_at_limit(self) -> None:
        """'used = 1M ' left-justified to TEXT_LIMIT returns 1048576."""
        text = "used = 1M ".ljust(TEXT_LIMIT)
        assert swap_bytes(text) == 1_048_576

    def test_used_1m_one_over_limit(self) -> None:
        """'used = 1M ' padded one char over TEXT_LIMIT is rejected."""
        text = "used = 1M ".ljust(TEXT_LIMIT) + " "
        assert swap_bytes(text) is None

    def test_used_1m_non_ascii(self) -> None:
        r"""'used = 1M \xff' is rejected for non-ASCII."""
        text = "used = 1M \xff"
        assert swap_bytes(text) is None

    def test_8388608g_rejected(self) -> None:
        """One past largest safe byte count is rejected."""
        text = "used = 8388608G"
        assert swap_bytes(text) is None

    def test_8388607g_exact(self) -> None:
        """8388607G equals exactly 8388607 * 2**30."""
        text = "used = 8388607G"
        assert swap_bytes(text) == 8388607 * (2**30)
