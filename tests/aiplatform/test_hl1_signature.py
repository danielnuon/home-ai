"""Tests for normalize and signature in scripts/local-coder/heal.py."""

import hashlib
import sys
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import heal  # noqa: E402


def test_normalize_iso_times() -> None:
    """Both ISO time formats normalize to <time>."""
    assert heal.normalize("run at 2026-12-01T10:30:00Z") == "run at <time>"
    assert heal.normalize("run at 2026-12-01 10:30:00.123+02:00") == "run at <time>"


def test_normalize_tmp_paths() -> None:
    """Both /tmp/ and /private/var/folders/ paths become <tmp>."""
    assert heal.normalize("see /tmp/pytest-of-x/a.log now") == "see <tmp> now"
    assert heal.normalize("see /private/var/folders/abc/123.log now") == "see <tmp> now"


def test_normalize_hex_with_digit() -> None:
    """Hex runs with 7+ chars and at least one digit become <hex>."""
    assert heal.normalize("commit deadbeef12 failed") == "commit <hex> failed"
    # No digit in hex run -> stays as is
    assert heal.normalize("abcdefab") == "abcdefab"
    # Not hex at all -> stays
    assert heal.normalize("facade") == "facade"


def test_normalize_digits() -> None:
    """Digit runs become <n>; time is normalized first so it doesn't split."""
    assert heal.normalize("line 42 col 7") == "line <n> col <n>"


def test_normalize_strips_spaces() -> None:
    """Leading and trailing spaces are stripped."""
    assert heal.normalize("  hello world  ") == "hello world"


def test_signature_pytest_x() -> None:
    """signature('pytest', 'x') equals the documented sha256 expression."""
    expected = hashlib.sha256(("pytest\n" + heal.normalize("x")).encode()).hexdigest()[:16]
    result = heal.signature("pytest", "x")
    assert result == expected
    assert len(result) == 16
    assert all(c in "0123456789abcdef" for c in result)


def test_signature_same_differing_number() -> None:
    """Lines differing only in a number give the same signature."""
    s1 = heal.signature("ruff", "line 42 col 7")
    s2 = heal.signature("ruff", "line 99 col 3")
    assert s1 == s2


def test_signature_same_differing_tmp() -> None:
    """Lines differing only in a /tmp path give the same signature."""
    s1 = heal.signature("ruff", "see /tmp/a.log now")
    s2 = heal.signature("ruff", "see /tmp/b.log now")
    assert s1 == s2


def test_signature_same_differing_time() -> None:
    """Lines differing only in a time give the same signature."""
    s1 = heal.signature("ruff", "run at 2026-12-01T10:30:00Z")
    s2 = heal.signature("ruff", "run at 2026-12-01 10:30:00.123+02:00")
    assert s1 == s2


def test_signature_different_check_names() -> None:
    """Different check names give different signatures."""
    s1 = heal.signature("ruff", "error")
    s2 = heal.signature("mypy", "error")
    assert s1 != s2


def test_signature_newline_separator() -> None:
    """signature('ab', 'c') differs from signature('a', 'bc')."""
    s1 = heal.signature("ab", "c")
    s2 = heal.signature("a", "bc")
    assert s1 != s2


@given(
    text=st.text(
        min_size=0, max_size=200, alphabet=st.characters(blacklist_categories=("Zl", "Zp"))
    )
)
@settings(max_examples=200)
def test_normalize_idempotent(text: str) -> None:
    """Normalize is idempotent for any text without line breaks."""
    assert heal.normalize(heal.normalize(text)) == heal.normalize(text)
