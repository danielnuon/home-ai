"""Tests for restating_comments in slop_check."""

import pytest

from aiplatform.development.slop_check import restating_comments


def test_get_user_name_is_flagged() -> None:
    """A comment repeating the next line's identifiers is found."""
    source = "# get the user name\nuser_name = get_user()\n"
    findings = restating_comments(source)
    assert len(findings) == 1
    assert findings[0].rule == "restating-comment"
    assert findings[0].line == 1
    assert findings[0].text == "get the user name"


def test_load_config_file_is_flagged() -> None:
    """A comment repeating the next line's identifiers is found."""
    source = "# load config file\nconfig = load_config_file(path)\n"
    findings = restating_comments(source)
    assert len(findings) == 1
    assert findings[0].line == 1
    assert findings[0].text == "load config file"


def test_reason_comment_not_flagged() -> None:
    """A comment giving a reason is not flagged as restating."""
    source = "# retry: the API drops the first call\nretry_api()\n"
    findings = restating_comments(source)
    assert len(findings) == 0


def test_one_word_comment_not_flagged() -> None:
    """A one-word comment is not flagged (needs at least 2 words)."""
    source = "# get\nuser_name = get_user()\n"
    findings = restating_comments(source)
    assert len(findings) == 0


def test_inline_comment_not_flagged() -> None:
    """An inline comment after code is not flagged."""
    source = "user_name = get_user()  # get the user name\n"
    findings = restating_comments(source)
    assert len(findings) == 0


def test_blank_lines_skipped() -> None:
    """Blank lines between comment and code are skipped to the next code line."""
    source = "# get the user name\n\n\nuser_name = get_user()\n"
    findings = restating_comments(source)
    assert len(findings) == 1
    assert findings[0].line == 1


def test_other_comments_skipped() -> None:
    """Other comments between comment and code are skipped to the next code line."""
    source = "# get the user name\n# some other comment\nuser_name = get_user()\n"
    findings = restating_comments(source)
    assert len(findings) == 1
    assert findings[0].line == 1


def test_camelcase_split() -> None:
    """CamelCase identifiers are split when extracting line words."""
    source = "# parse header\nparseHeader(x)\n"
    findings = restating_comments(source)
    assert len(findings) == 1
    assert findings[0].line == 1
    assert findings[0].text == "parse header"


def test_stopwords_ignored() -> None:
    """Stopwords in a comment are ignored when checking for restating."""
    source = "# get the user name\nuser_name = get_user()\n"
    findings = restating_comments(source)
    assert len(findings) == 1
    # "get" and "the" are stopwords, so only "user" and "name" matter
    assert findings[0].text == "get the user name"


def test_last_line_comment_not_flagged() -> None:
    """A comment on the last line with no code after it is not found."""
    source = "user_name = get_user()\n# get the user name\n"
    findings = restating_comments(source)
    assert len(findings) == 0


def test_unparseable_source_raises() -> None:
    """Unparseable source raises ValueError."""
    source = "def foo(\n"
    with pytest.raises(ValueError, match="does not parse"):
        restating_comments(source)


def test_next_code_line_may_carry_a_trailing_comment() -> None:
    """A code line with a trailing comment is still the next code line (review fix)."""
    from aiplatform.development.slop_check import restating_comments

    source = "# load user config\nload_user_config()  # see docs\nother_thing()\n"
    assert [f.line for f in restating_comments(source)] == [1]


def test_one_word_comment_never_restates() -> None:
    """A comment needs at least two words to restate the next line."""
    from aiplatform.development.slop_check import restating_comments

    assert restating_comments("# load\nload()\n") == []


def test_trailing_comment_never_restates() -> None:
    """Only a comment alone on its line counts."""
    from aiplatform.development.slop_check import restating_comments

    assert restating_comments("x = 1  # load config\nload_config()\n") == []


def test_two_letter_comment_words_are_ignored() -> None:
    """Comment words shorter than 3 letters don't count, so 'do' can't block a finding."""
    from aiplatform.development.slop_check import restating_comments

    assert [f.line for f in restating_comments("# do load config\nload_config()\n")] == [1]
