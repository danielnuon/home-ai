"""Tests for used_bytes unified-memory estimation."""

from __future__ import annotations

import pytest

from aiplatform.operations.mini_usage import used_bytes

# --- Happy-path examples ---------------------------------------------------


class TestHappyPath:
    """Basic valid-input scenarios."""

    def test_4k_basic(self) -> None:
        """4K page size with single active page yields 4096 bytes."""
        assert used_bytes(4096, 1, 0, 0, 4096) == 4096

    def test_16k_basic(self) -> None:
        """16K page size with single active page yields 16384 bytes."""
        assert used_bytes(16384, 1, 0, 0, 16384) == 16384

    def test_multiple_pages(self) -> None:
        """Sum of active, wired and compressed pages."""
        assert used_bytes(4096, 2, 3, 1, 65536) == 24576

    def test_all_categories(self) -> None:
        """All three page categories contribute."""
        assert used_bytes(4096, 1, 1, 1, 16384) == 12288


# --- Zero pages -------------------------------------------------------------


class TestZeroPages:
    """Zero-page inputs."""

    def test_all_zero(self) -> None:
        """All page counts are zero."""
        assert used_bytes(4096, 0, 0, 0, 4096) == 0

    def test_total_bytes_larger(self) -> None:
        """Zero pages with larger total capacity."""
        assert used_bytes(4096, 0, 0, 0, 65536) == 0


# --- Exact total boundary ---------------------------------------------------


class TestExactBoundary:
    """Boundary where used equals total."""

    def test_exact_total(self) -> None:
        """Used bytes equal total_bytes exactly."""
        assert used_bytes(4096, 1, 0, 0, 4096) == 4096

    def test_exact_total_16k(self) -> None:
        """Used bytes equal total_bytes with 16K pages."""
        assert used_bytes(16384, 1, 0, 0, 16384) == 16384


# --- One page over boundary -------------------------------------------------


class TestOnePageOver:
    """Used exceeds total_bytes."""

    def test_one_page_over_4k(self) -> None:
        """One page over total_bytes returns None."""
        assert used_bytes(4096, 2, 0, 0, 4096) is None

    def test_one_page_over_16k(self) -> None:
        """One page over total_bytes with 16K pages returns None."""
        assert used_bytes(16384, 2, 0, 0, 16384) is None


# --- Each category varied ---------------------------------------------------


class TestCategoryVariation:
    """Varying individual categories."""

    def test_active_only(self) -> None:
        """Only active pages."""
        assert used_bytes(4096, 3, 0, 0, 16384) == 12288

    def test_wired_only(self) -> None:
        """Only wired pages."""
        assert used_bytes(4096, 0, 3, 0, 16384) == 12288

    def test_compressed_only(self) -> None:
        """Only compressed pages."""
        assert used_bytes(4096, 0, 0, 3, 16384) == 12288

    def test_active_and_wired(self) -> None:
        """Active and wired pages."""
        assert used_bytes(4096, 1, 1, 0, 16384) == 8192

    def test_all_categories(self) -> None:
        """All three categories non-zero."""
        assert used_bytes(4096, 1, 2, 3, 65536) == 24576


# --- Negative inputs --------------------------------------------------------


class TestNegativeInputs:
    """Negative page counts."""

    def test_negative_active(self) -> None:
        """Negative active pages."""
        with pytest.raises(ValueError):
            used_bytes(4096, -1, 0, 0, 4096)

    def test_negative_wired(self) -> None:
        """Negative wired pages."""
        with pytest.raises(ValueError):
            used_bytes(4096, 0, -1, 0, 4096)

    def test_negative_compressed(self) -> None:
        """Negative compressed pages."""
        with pytest.raises(ValueError):
            used_bytes(4096, 0, 0, -1, 4096)


# --- Boolean inputs ---------------------------------------------------------


class TestBooleanInputs:
    """Boolean values should be rejected."""

    def test_bool_active(self) -> None:
        """Boolean active value raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(4096, True, 0, 0, 4096)

    def test_bool_wired(self) -> None:
        """Boolean wired value raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(4096, 0, False, 0, 4096)

    def test_bool_compressed(self) -> None:
        """Boolean compressed value raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(4096, 0, 0, True, 4096)

    def test_bool_page_size(self) -> None:
        """Boolean page_size value raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(True, 1, 0, 0, 4096)

    def test_bool_total_bytes(self) -> None:
        """Boolean total_bytes value raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(4096, 1, 0, 0, True)


# --- Unsupported page size --------------------------------------------------


class TestUnsupportedPageSize:
    """Unsupported page sizes."""

    def test_8k_page_size(self) -> None:
        """8K page size is not supported."""
        with pytest.raises(ValueError):
            used_bytes(8192, 1, 0, 0, 8192)

    def test_1k_page_size(self) -> None:
        """1K page size is not supported."""
        with pytest.raises(ValueError):
            used_bytes(1024, 1, 0, 0, 1024)


# --- Invalid total_bytes ----------------------------------------------------


class TestInvalidTotalBytes:
    """Invalid total_bytes values."""

    def test_zero_total_bytes(self) -> None:
        """Zero total_bytes is invalid."""
        with pytest.raises(ValueError):
            used_bytes(4096, 0, 0, 0, 0)

    def test_negative_total_bytes(self) -> None:
        """Negative total_bytes is invalid."""
        with pytest.raises(ValueError):
            used_bytes(4096, 0, 0, 0, -1)

    def test_exceeds_max_total_bytes(self) -> None:
        """total_bytes exceeding 2^53-1 is invalid."""
        with pytest.raises(ValueError):
            used_bytes(4096, 0, 0, 0, 2**53)


# --- Page count exceeds capacity --------------------------------------------


class TestExceedsCapacity:
    """Page count exceeding total_bytes // page_size."""

    def test_active_exceeds(self) -> None:
        """Active pages exceed capacity returns None."""
        assert used_bytes(4096, 2, 0, 0, 4096) is None

    def test_wired_exceeds(self) -> None:
        """Wired pages exceed capacity returns None."""
        assert used_bytes(4096, 0, 2, 0, 4096) is None

    def test_compressed_exceeds(self) -> None:
        """Compressed pages exceed capacity returns None."""
        assert used_bytes(4096, 0, 0, 2, 4096) is None

    def test_sum_exceeds(self) -> None:
        """Sum of pages exceeds capacity but each individually valid."""
        assert used_bytes(4096, 1, 1, 0, 4096) is None


# --- Non-int inputs ---------------------------------------------------------


class TestNonIntInputs:
    """Non-integer argument types."""

    def test_float_page_size(self) -> None:
        """Float page_size raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(4096.0, 1, 0, 0, 4096)

    def test_float_active(self) -> None:
        """Float active raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(4096, 1.0, 0, 0, 4096)

    def test_string_total_bytes(self) -> None:
        """String total_bytes raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(4096, 1, 0, 0, "4096")
