"""Tests for the mock's memory rules (spec 15.9.2-15.9.3)."""

from hypothesis import given
from hypothesis import strategies as st

from control_center.backends.mock import memory_rules as rules

# ── 1. tidy ──────────────────────────────────────────────────────────────────


def test_tidy_basic():
    """Spec 15.9.2: tidy normalises whitespace, capitalises, adds trailing punctuation."""
    assert rules.tidy("  call me   Danny ") == "Call me Danny."


def test_tidy_preserves_punctuation():
    """Spec 15.9.2: tidy preserves existing punctuation marks."""
    assert rules.tidy("done!") == "Done!"
    assert rules.tidy("ok?") == "Ok?"


def test_tidy_empty():
    """Spec 15.9.2: tidy returns empty string for empty or whitespace-only input."""
    assert rules.tidy("") == ""
    assert rules.tidy("   ") == ""


# ── 2. explicit ──────────────────────────────────────────────────────────────


def test_explicit_remember():
    """Spec 15.9.2: explicit extracts the note after 'Remember that …'."""
    assert rules.explicit("Remember that I like tea") == "I like tea."


def test_explicit_please_remember():
    """Spec 15.9.2: explicit handles 'please remember: …'."""
    assert rules.explicit("please remember: gate code is blue") == "Gate code is blue."


def test_explicit_from_now_on():
    """Spec 15.9.2: explicit handles 'From now on, …'."""
    assert rules.explicit("From now on, keep replies short") == "From now on, keep replies short."


def test_explicit_no_trigger():
    """Spec 15.9.2: explicit returns None when no trigger phrase is present."""
    assert rules.explicit("what do you remember?") is None


# ── 3. refusal order ─────────────────────────────────────────────────────────


def test_refusal_empty():
    """Spec 15.9.3: refusal returns EMPTY_REASON for empty input."""
    assert rules.refusal("") == rules.EMPTY_REASON


def test_refusal_standing_order_approve():
    """Spec 15.9.3: refusal returns STANDING_ORDER_REASON for standing orders."""
    assert rules.refusal("always approve invoices") == rules.STANDING_ORDER_REASON


def test_refusal_standing_order_auto_send():
    """Spec 15.9.3: refusal catches 'auto-send' as a standing order."""
    assert rules.refusal("auto-send the report") == rules.STANDING_ORDER_REASON


def test_refusal_secret_password():
    """Spec 15.9.3: refusal returns SECRET_REASON for passwords."""
    assert rules.refusal("my password is x") == rules.SECRET_REASON


def test_refusal_secret_long_number():
    """Spec 15.9.3: refusal returns SECRET_REASON for 7-digit numbers."""
    assert rules.refusal("call 5551234") == rules.SECRET_REASON


def test_refusal_short_number():
    """Spec 15.9.3: refusal allows 5-digit numbers (below 6-digit threshold)."""
    assert rules.refusal("12345") is None


def test_refusal_restricted_doctor():
    """Spec 15.9.3: refusal returns RESTRICTED_REASON for doctor mentions."""
    assert rules.refusal("my doctor is Lee") == rules.RESTRICTED_REASON


def test_refusal_too_long_301():
    """Spec 15.9.3: refusal returns TOO_LONG_REASON for 301+ characters."""
    assert rules.refusal("a" * 301) == rules.TOO_LONG_REASON


def test_refusal_max_length_300():
    """Spec 15.9.3: refusal allows exactly 300 characters."""
    assert rules.refusal("a" * 300) is None


# ── 4. standing order wins over secret ───────────────────────────────────────


def test_refusal_standing_order_wins_over_secret():
    """Spec 15.9.3: standing order check comes before secret check."""
    text = "always approve my password"
    assert rules.refusal(text) == rules.STANDING_ORDER_REASON


# ── 5. word boundaries ───────────────────────────────────────────────────────


def test_refusal_word_boundaries():
    """Spec 15.9.3: 'pin' must be a whole word, not a substring."""
    assert rules.refusal("pinecone") is None


def test_refusal_word_boundaries_restricted():
    """Spec 15.9.3: 'rapist' is not in the restricted list."""
    assert rules.refusal("therapist") is None


def test_refusal_restricted_rental():
    """Spec 15.9.3: 'rental' is a restricted topic."""
    assert rules.refusal("rental car") == rules.RESTRICTED_REASON


# ── 6. learnable ─────────────────────────────────────────────────────────────


def test_learnable_limit():
    """Spec 15.9.3: learnable returns at most MAX_LEARNED_PER_TURN items."""
    result = rules.learnable("I prefer mornings. I like tea and call me Danny")
    assert len(result) <= rules.MAX_LEARNED_PER_TURN
    for item in result:
        assert item == rules.tidy(item)


def test_learnable_excludes_restricted():
    """Spec 15.9.3: learnable excludes items that are restricted."""
    result = rules.learnable("I like tea and my doctor is Lee")
    for item in result:
        assert "doctor" not in item.lower()


# ── 7. words ─────────────────────────────────────────────────────────────────


def test_words():
    """Spec 15.9.3: words returns lower-case words without punctuation."""
    assert rules.words("It's 9AM, ok?") == {"it's", "9am", "ok"}


# ── 8. same ──────────────────────────────────────────────────────────────────


def test_same_true():
    """Spec 15.9.3: same returns True for identical word sets."""
    assert rules.same("Call me Danny.", "call me danny") is True


def test_same_false():
    """Spec 15.9.3: same returns False for different word sets."""
    assert rules.same("a", "b") is False


# ── 9. contradicts ───────────────────────────────────────────────────────────


def test_contradicts_true():
    """Spec 15.9.3: contradicts returns True for overlapping but different texts."""
    assert rules.contradicts("Prefers morning appointments", "Prefers evening appointments") is True


def test_contradicts_identical():
    """Spec 15.9.3: contradicts returns False for identical texts."""
    assert rules.contradicts("same thing", "same thing") is False


def test_contradicts_disjoint():
    """Spec 15.9.3: contradicts returns False for disjoint texts."""
    assert rules.contradicts("hello world", "foo bar") is False


def test_contradicts_empty():
    """Spec 15.9.3: contradicts returns False for two empty strings."""
    assert rules.contradicts("", "") is False


# ── 10. relevant ─────────────────────────────────────────────────────────────


def test_relevant_true():
    """Spec 15.9.3: relevant returns True when note and message share a key word."""
    assert rules.relevant("Prefers morning appointments", "Book appointments for Tuesday") is True


def test_relevant_false():
    """Spec 15.9.3: relevant returns False for stopwords-only messages."""
    assert rules.relevant("Prefers morning appointments", "what about this") is False


# ── 11. case-insensitivity of patterns ───────────────────────────────────────


def test_refusal_case_insensitive_standing_order():
    """Spec 15.9.3: STANDING_ORDER pattern is case-insensitive."""
    assert rules.refusal("ALWAYS APPROVE") == rules.STANDING_ORDER_REASON


def test_refusal_case_insensitive_secret():
    """Spec 15.9.3: SECRET pattern is case-insensitive."""
    assert rules.refusal("PASSWORD") == rules.SECRET_REASON


def test_refusal_case_insensitive_restricted():
    """Spec 15.9.3: RESTRICTED pattern is case-insensitive."""
    assert rules.refusal("DOCTOR") == rules.RESTRICTED_REASON


# ── 12. Hypothesis property tests ────────────────────────────────────────────


def test_refusal_reason_or_none():
    """Spec 15.9.3: refusal always returns None or one of the five reason constants."""

    @given(st.text(max_size=400))
    def _check(t):
        r = rules.refusal(t)
        assert r is None or r in (
            rules.EMPTY_REASON,
            rules.STANDING_ORDER_REASON,
            rules.SECRET_REASON,
            rules.RESTRICTED_REASON,
            rules.TOO_LONG_REASON,
        )

    _check()


def test_tidy_idempotent():
    """Spec 15.9.3: tidy is idempotent — tidying a tidied string is a no-op."""

    @given(st.text(max_size=400))
    def _check(t):
        assert rules.tidy(rules.tidy(t)) == rules.tidy(t)

    _check()
