"""Tests for swap_bytes byte-conversion from synthetic macOS swap lines.

Verifies correct parsing of the used field, suffix handling, and that
every invalid or ambiguous input returns None.
"""


def _import_swap_bytes():
    """Import swap_bytes so collection succeeds at import time."""
    from aiplatform.operations.mini_sensors import swap_bytes

    return swap_bytes


def _call_swap_bytes(text: str):
    """Call swap_bytes, re-importing each time so collection is clean."""
    swap_bytes = _import_swap_bytes()
    return swap_bytes(text)


def test_synthetic_macos_line_returns_used_bytes():
    """The synthetic macOS line yields 7*1048576+262144 for used=7.25M."""
    line = "total = 1024.00M  used = 7.25M  free = 1016.75M  (encrypted)"
    result = _call_swap_bytes(line)
    assert result == 7 * 1048576 + 262144


def test_zero_point_zero_m_returns_zero():
    """used = 0.00M returns 0 (genuine zero, not None)."""
    line = "total = 1024.00M  used = 0.00M  free = 1024.00M"
    result = _call_swap_bytes(line)
    assert result == 0


def test_giga_suffix_converts_correctly():
    """used = 1.5G converts to 1.5 * 2**30 bytes."""
    line = "total = 2.0G  used = 1.5G  free = 0.5G"
    result = _call_swap_bytes(line)
    assert result == int(1.5 * 1024**3)


def test_extra_spacing_around_equals():
    """Extra spaces around '=' signs are handled."""
    line = "total = 1024.00M   used  =  5.00M   free = 1019.00M"
    result = _call_swap_bytes(line)
    assert result == 5 * 1048576


def test_12_34m_rounds_to_nearest_byte():
    """used = 12.34M rounds to the nearest integer byte."""
    line = "total = 1024.00M  used = 12.34M  free = 1011.66M"
    result = _call_swap_bytes(line)
    assert result == round(12.34 * 1048576)


def test_missing_used_field_returns_none():
    """A line without a used field returns None."""
    line = "total = 1024.00M  free = 1016.75M"
    result = _call_swap_bytes(line)
    assert result is None


def test_multiple_used_fields_returns_none():
    """A line with more than one used= field returns None."""
    line = "used = 5.00M  total = 1024.00M  used = 7.00M  free = 1017.00M"
    result = _call_swap_bytes(line)
    assert result is None


def test_negative_value_returns_none():
    """A negative used value returns None."""
    line = "total = 1024.00M  used = -1.00M  free = 1025.00M"
    result = _call_swap_bytes(line)
    assert result is None


def test_unsupported_suffix_returns_none():
    """An unsupported suffix (K, T, P) returns None."""
    line = "total = 1024.00K  used = 7.25K  free = 1016.75K"
    result = _call_swap_bytes(line)
    assert result is None


def test_malformed_decimal_returns_none():
    """A malformed decimal like 'used = .M' returns None."""
    line = "total = 1024.00M  used = .M  free = 1024.00M"
    result = _call_swap_bytes(line)
    assert result is None


def test_numeric_string_with_trailing_junk_returns_none():
    """A value like '7.25Mx' has trailing junk and returns None."""
    line = "total = 1024.00M  used = 7.25Mx  free = 1016.75M"
    result = _call_swap_bytes(line)
    assert result is None


def test_number_over_2_53_minus_1_bytes_returns_none():
    """A used value producing more than 2**53-1 bytes returns None."""
    line = "total = 8000000000000.00M  used = 8000000000000.00M  free = 0.00M"
    result = _call_swap_bytes(line)
    assert result is None


def test_very_long_digit_run_returns_none():
    """A used value with a very long digit run returns None."""
    line = "total = 1024.00M  used = 123456789012345678901234567890.00M  free = 0.00M"
    result = _call_swap_bytes(line)
    assert result is None
