"""Tests for parse_spec edge cases in job entry review (jr1).

Covers mutation-gate behaviour: trailing comment stripping, quoted scalars,
title fallback, empty-id refusal, multi-line instructions, unknown keys,
inline-list rejection, repeated-key refusal, heading-terminated instructions,
and bracket-only titles.
"""

import pytest

from aiplatform.jobs.__main__ import parse_spec


def _spec(  # noqa: PLR0913,PLR0917
    id: str = "my-id",
    job: str = "draft",
    persona: str = "reviewer",
    data_class: str = "internal",
    title: str = "My Title",
    instructions: str = "Do the thing.",
    inputs: str = "",
) -> str:
    """Build a synthetic job-spec text with the given fields."""
    lines = [
        "---",
        f"id: {id}",
        f"job: {job}",
        f"persona: {persona}",
        f"data_class: {data_class}",
        f"title: {title}",
        "---",
        "",
        "## Instructions",
        instructions,
    ]
    if inputs:
        lines.extend(["", "## Inputs", inputs])
    return "\n".join(lines)


class TestTrailingCommentStripping:
    """A trailing whitespace-plus-# comment is stripped from id, job and title."""

    def test_id_trailing_comment_stripped(self) -> None:
        """Id with a trailing # comment yields the bare value."""
        text = _spec(id="my-id  # a comment")
        spec = parse_spec(text)
        assert spec.id == "my-id"

    def test_job_trailing_comment_stripped(self) -> None:
        """Job with a trailing # comment yields the bare value."""
        text = _spec(job="draft  # the job")
        spec = parse_spec(text)
        assert spec.kind == "draft"

    def test_title_trailing_comment_stripped(self) -> None:
        """Title with a trailing # comment yields the bare value."""
        text = _spec(title="My Title  # note")
        spec = parse_spec(text)
        assert spec.title == "My Title"


class TestSingleQuotedScalars:
    """Single-quoted scalars are unquoted."""

    def test_single_quoted_id(self) -> None:
        """A single-quoted id is unquoted."""
        text = _spec(id="'my-id'")
        spec = parse_spec(text)
        assert spec.id == "my-id"

    def test_single_quoted_title(self) -> None:
        """A single-quoted title is unquoted."""
        text = _spec(title="'My Title'")
        spec = parse_spec(text)
        assert spec.title == "My Title"


class TestEmptyTitleFallback:
    """A quoted empty title falls back to id."""

    def test_empty_quoted_title_falls_back_to_id(self) -> None:
        """title: '' falls back to the id value."""
        text = _spec(id="fallback-id", title="''")
        spec = parse_spec(text)
        assert spec.title == "fallback-id"

    def test_empty_unquoted_title_falls_back_to_id(self) -> None:
        """title: (empty) falls back to the id value."""
        text = _spec(id="fallback-id", title="")
        spec = parse_spec(text)
        assert spec.title == "fallback-id"


class TestEmptyIdRefused:
    """An empty quoted id is refused."""

    def test_empty_quoted_id_raises(self) -> None:
        """id: '' raises ValueError."""
        text = _spec(id="''")
        with pytest.raises(ValueError, match="id"):
            parse_spec(text)

    def test_empty_unquoted_id_raises(self) -> None:
        """id: (empty) raises ValueError."""
        text = _spec(id="")
        with pytest.raises(ValueError, match="id"):
            parse_spec(text)


class TestTwoLineInstruction:
    """A two-line instruction retains exactly its intervening newline."""

    def test_two_line_instruction_keeps_newline(self) -> None:
        """Instructions spanning two lines keep the newline between them."""
        text = _spec(instructions="Line one\nLine two")
        spec = parse_spec(text)
        assert spec.instructions == "Line one\nLine two"


class TestLineNotAKey:
    """A line that is not a key in front matter is ignored."""

    def test_non_key_line_ignored(self) -> None:
        """A bare word without colon is skipped."""
        text = _spec()
        text = text.replace("---\n", "---\nnon-key-line\n", 1)
        spec = parse_spec(text)
        assert spec.id == "my-id"


class TestUnrelatedKey:
    """An unrelated key in front matter is ignored."""

    def test_unrelated_key_ignored(self) -> None:
        """A key not in {id, job, persona, data_class, title} is ignored."""
        text = _spec()
        text = text.replace("---\n", "---\nfoo: bar\n", 1)
        spec = parse_spec(text)
        assert spec.id == "my-id"


class TestInlineListRejected:
    """An inline list is rejected for title and for persona."""

    def test_inline_list_for_title_raises(self) -> None:
        """title: [a, b] raises ValueError."""
        text = _spec(title="[a, b]")
        with pytest.raises(ValueError, match="title"):
            parse_spec(text)

    def test_inline_list_for_persona_raises(self) -> None:
        """persona: [a, b] raises ValueError."""
        text = _spec(persona="[a, b]")
        with pytest.raises(ValueError, match="persona"):
            parse_spec(text)


class TestRepeatedJobKey:
    """A repeated job key is refused."""

    def test_repeated_job_key_raises(self) -> None:
        """A second job: line raises ValueError."""
        text = _spec()
        text = text.replace("---\n", "---\nid: my-id\njob: draft\njob: triage\n", 1)
        with pytest.raises(ValueError, match="job"):
            parse_spec(text)


class TestInstructionsTrimmedAtSecondHeading:
    """Instructions are trimmed at a second ## heading."""

    def test_instructions_stops_at_next_heading(self) -> None:
        """Text after a second ## heading is not included in instructions."""
        text = _spec(instructions="First part\n\n## Other\nSecond part")
        spec = parse_spec(text)
        assert spec.instructions == "First part"


class TestBracketOnlyTitles:
    """A title with just an opening square bracket or just a closing square bracket is a scalar and must survive exactly."""  # noqa: E501

    def test_opening_bracket_title_survives(self) -> None:
        """title: [ is kept as-is."""
        text = _spec(title="[")
        spec = parse_spec(text)
        assert spec.title == "["

    def test_closing_bracket_title_survives(self) -> None:
        """title: ] is kept as-is."""
        text = _spec(title="]")
        spec = parse_spec(text)
        assert spec.title == "]"
