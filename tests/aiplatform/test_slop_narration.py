"""Tests for the narration function in slop_check."""

import pytest

from aiplatform.development.slop_check import narration


def test_this_function_phrase_found():
    """A comment with 'This function' yields a narration finding."""
    source = "# This function adds two numbers\n\ndef add(a, b):\n    return a + b\n"
    findings = narration(source)
    assert len(findings) == 1
    assert findings[0].rule == "narration"
    assert findings[0].line == 1
    assert findings[0].text == "This function adds two numbers"


def test_simply_phrase_found():
    """A comment with 'Simply' yields a narration finding."""
    source = "# Simply call it\n\ndef foo():\n    pass\n"
    findings = narration(source)
    assert len(findings) == 1
    assert findings[0].rule == "narration"
    assert findings[0].line == 1
    assert findings[0].text == "Simply call it"


def test_simplify_not_found():
    """'simplify' does not match 'simply' because of whole-word matching."""
    source = "# simplify later\n\ndef foo():\n    pass\n"
    findings = narration(source)
    assert len(findings) == 0


def test_thistle_not_found():
    """'thistle' does not match 'this' because of whole-word matching."""
    source = "# thistle\n\ndef foo():\n    pass\n"
    findings = narration(source)
    assert len(findings) == 0


def test_uppercase_matches():
    """Case-insensitive matching: 'THIS FUNCTION' matches 'this function'."""
    source = "# THIS FUNCTION adds numbers\n\ndef add(a, b):\n    return a + b\n"
    findings = narration(source)
    assert len(findings) == 1
    assert findings[0].rule == "narration"
    assert findings[0].line == 1


def test_two_phrases_one_finding():
    """A comment with two narration phrases yields exactly one finding."""
    source = "# This function simply adds numbers\n\ndef add(a, b):\n    return a + b\n"
    findings = narration(source)
    assert len(findings) == 1
    assert findings[0].rule == "narration"
    assert findings[0].line == 1


def test_phrase_in_string_not_found():
    """A narration phrase inside a string literal is not a comment."""
    source = 'x = "# This function adds numbers"\n'
    findings = narration(source)
    assert len(findings) == 0


def test_findings_in_line_order():
    """Findings are returned in the order they appear in the source."""
    source = (
        "# This function does one thing\n"
        "def foo():\n"
        "    pass\n"
        "# Now we do another\n"
        "def bar():\n"
        "    pass\n"
    )
    findings = narration(source)
    assert len(findings) == 2
    assert findings[0].line == 1
    assert findings[1].line == 4


def test_unparseable_source_raises_valueerror():
    """Unparseable source raises ValueError."""
    source = "def foo(\n"
    with pytest.raises(ValueError, match="does not parse"):
        narration(source)
