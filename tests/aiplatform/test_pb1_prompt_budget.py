"""Offline tests for scripts/local-coder/prompt_budget.within_budget."""

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
prompt_budget = importlib.import_module("prompt_budget")


def _fake_tokenizer(text: str) -> int:
    """Return a count unlike len(text): 3 * len(text)."""
    return len(text) * 3


# --- happy path ---


def test_below_limit() -> None:
    """Spec + excerpts total is strictly below 60 % of cap."""
    spec = "hello world"
    excerpts = ["file1.txt", "file2.txt"]
    cap = 1000
    assert prompt_budget.within_budget(spec, excerpts, cap, _fake_tokenizer) is True


def test_below_limit_small() -> None:
    """Spec tokens = 15, 60% of 50 = 30, 15 < 30 → True."""
    spec = "hello"
    excerpts: list[str] = []
    cap = 50
    assert prompt_budget.within_budget(spec, excerpts, cap, _fake_tokenizer) is True


def test_below_limit_medium() -> None:
    """Spec tokens = 33, 60% of 100 = 60, 33 < 60 → True."""
    spec = "hello world"
    excerpts: list[str] = []
    cap = 100
    assert prompt_budget.within_budget(spec, excerpts, cap, _fake_tokenizer) is True


def test_at_limit() -> None:
    """Total equals exactly 60 % of cap → False."""
    spec = "x"
    excerpts: list[str] = ["a"]
    cap = 10
    # spec=3, excerpt=3, total=6, 60% of 10=6, 6*100=600, 10*60=600, 600<600 → False
    assert prompt_budget.within_budget(spec, excerpts, cap, _fake_tokenizer) is False


def test_over_limit() -> None:
    """Total exceeds 60 % of cap → False."""
    spec = "x"
    excerpts: list[str] = ["a", "a"]
    cap = 10
    # spec=3, excerpts=3+3=6, total=9, 60% of 10=6, 9*100=900, 10*60=600, 900<600 → False
    assert prompt_budget.within_budget(spec, excerpts, cap, _fake_tokenizer) is False


def test_at_limit_cap_15() -> None:
    """cap=15, 60% of 15=9, spec=3+excerpts=6, total=9, 9*100=900, 15*60=900 → False."""
    spec = "x"
    excerpts: list[str] = ["a", "a"]
    cap = 15
    assert prompt_budget.within_budget(spec, excerpts, cap, _fake_tokenizer) is False


def test_over_limit_cap_15() -> None:
    """cap=15, 60% of 15=9, spec=3+excerpts=9, total=12, 12*100=1200, 15*60=900 → False."""
    spec = "x"
    excerpts: list[str] = ["a", "a", "a"]
    cap = 15
    assert prompt_budget.within_budget(spec, excerpts, cap, _fake_tokenizer) is False


def test_boundary_precision_huge_cap() -> None:
    """cap=10000 (multiple of 5), 60%=6000, test threshold-1, threshold, threshold+1."""
    spec = "x"
    excerpts: list[str] = []
    cap = 10000
    threshold = cap * 60 // 100  # 6000

    # threshold - 1: should be True
    def counting_tokenizer(text: str) -> int:
        return threshold - 1

    assert prompt_budget.within_budget(spec, excerpts, cap, counting_tokenizer) is True

    # threshold: should be False (exactly at 60%)
    def counting_tokenizer2(text: str) -> int:
        return threshold

    assert prompt_budget.within_budget(spec, excerpts, cap, counting_tokenizer2) is False

    # threshold + 1: should be False
    def counting_tokenizer3(text: str) -> int:
        return threshold + 1

    assert prompt_budget.within_budget(spec, excerpts, cap, counting_tokenizer3) is False


def test_very_large_cap() -> None:
    """Works with very large caps."""
    spec = "x"
    excerpts: list[str] = []
    cap = 10**9
    assert prompt_budget.within_budget(spec, excerpts, cap, _fake_tokenizer) is True


def test_empty_excerpts() -> None:
    """Empty excerpts list is allowed."""
    spec = "hello"
    cap = 100
    assert prompt_budget.within_budget(spec, [], cap, _fake_tokenizer) is True


def test_duplicate_excerpts_in_generator() -> None:
    """Duplicate excerpts from a generator are each counted."""

    def gen() -> Iterator[str]:
        yield "a"
        yield "a"

    spec = "x"
    cap = 1000
    # spec=3, excerpts=3+3=6, total=9, 60% of 1000=600, 9<600 → True
    assert prompt_budget.within_budget(spec, gen(), cap, _fake_tokenizer) is True


# --- ValueError cases ---


def test_blank_spec() -> None:
    """Blank spec raises ValueError."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("", [], 100, _fake_tokenizer)


def test_whitespace_only_spec() -> None:
    """Whitespace-only spec raises ValueError."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("   ", [], 100, _fake_tokenizer)


def test_bool_cap() -> None:
    """Bool cap raises ValueError."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("x", [], True, _fake_tokenizer)


def test_negative_cap() -> None:
    """Negative cap raises ValueError."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("x", [], -1, _fake_tokenizer)


def test_zero_cap() -> None:
    """Zero cap raises ValueError."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("x", [], 0, _fake_tokenizer)


def test_non_int_cap() -> None:
    """Float cap raises ValueError."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("x", [], 1.5, _fake_tokenizer)


def test_string_as_excerpts() -> None:
    """A string passed as excerpts raises ValueError."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("x", "not an iterable", 100, _fake_tokenizer)


def test_non_string_excerpt() -> None:
    """Non-string excerpt raises ValueError."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("x", [123], 100, _fake_tokenizer)


def test_bool_excerpt() -> None:
    """Bool excerpt raises ValueError."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("x", [True], 100, _fake_tokenizer)


def test_tokenizer_returns_bool() -> None:
    """Tokenizer returning bool raises ValueError."""

    def bad_tokenizer(text: str) -> int:
        return True  # type: ignore[return-value]

    with pytest.raises(ValueError):
        prompt_budget.within_budget("x", [], 100, bad_tokenizer)


def test_tokenizer_returns_negative() -> None:
    """Tokenizer returning negative raises ValueError."""

    def bad_tokenizer(text: str) -> int:
        return -1

    with pytest.raises(ValueError):
        prompt_budget.within_budget("x", [], 100, bad_tokenizer)


def test_tokenizer_returns_non_int() -> None:
    """Tokenizer returning float raises ValueError."""

    def bad_tokenizer(text: str) -> int:
        return 1.5

    with pytest.raises(ValueError):
        prompt_budget.within_budget("x", [], 100, bad_tokenizer)


def test_tokenizer_returns_zero_for_nonempty() -> None:
    """Tokenizer returning zero for nonempty text raises ValueError."""

    def bad_tokenizer(text: str) -> int:
        return 0

    with pytest.raises(ValueError):
        prompt_budget.within_budget("x", [], 100, bad_tokenizer)


def test_tokenizer_raises() -> None:
    """Tokenizer exceptions propagate."""

    def bad_tokenizer(text: str) -> int:
        raise RuntimeError("broken")

    with pytest.raises(RuntimeError):
        prompt_budget.within_budget("x", [], 100, bad_tokenizer)
