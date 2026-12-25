"""Tests for negation handling in owner_hint (rfs5).

Verifies:
- False cases: negation words correctly suppress the hint.
- True cases: "never" does not match mid-word; curly apostrophe works.
- Code block and quoted-line handling with negation.
"""

from aiplatform.inference.owner_hint import owner_hint


def test_false_negations():
    """Negation should suppress the hint."""
    # Curly apostrophe versions
    assert owner_hint("don\u2019t think hard") is False
    assert owner_hint("DON\u2019T think harder") is False
    assert owner_hint("please don\u2019t\nuse the best model") is False
    # Straight apostrophe version (should also be negated)
    assert owner_hint("don't  think hard") is False


def test_true_never_midword():
    """'never' should not match as negation when part of a longer word."""
    # "whenever" contains "never" but as part of a longer word
    assert owner_hint("whenever think hard") is True
    # "never" at the start of a sentence before "think hard" — should be negation
    # But the spec says "whenever think hard" is True, meaning "never" inside
    # "whenever" doesn't count. The \b word boundary handles this.
    # However "never mind" has "never" as a standalone word before "mind"
    # not before "think hard", so it should be True
    assert owner_hint("think hard, never mind") is True


def test_true_curly_apostrophe_contexts():
    """Curly apostrophe negation only applies when directly before the phrase."""
    # "don't worry, think hard" — negation is not directly before "think hard"
    assert owner_hint("don\u2019t worry, think hard") is True
    # "don't think hard. No, wait: think hard" — first match is negated,
    # but second "think hard" is not negated
    assert owner_hint("don\u2019t think hard. No, wait: think hard") is True


def test_code_block_negation():
    """Code block removal interacts with negation."""
    # "think hard" inside code blocks is removed, so no hint
    assert owner_hint("text\n```\nthink hard\n```\nmore") is False
    # "think hard" after code blocks, not negated — is a hint
    assert owner_hint("```\nx\n```\nthink hard") is True
