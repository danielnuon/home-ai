"""Offline tests for read_sections.commands extraction."""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
read_sections = importlib.import_module("read_sections")


def _make_spec(*sections: str) -> str:
    """Join sections with markdown headings."""
    return "\n\n".join(sections)


class TestOrdinaryNumericAndQuoted:
    """Test ordinary numeric and quoted forms."""

    def test_single_numeric_command(self) -> None:
        """One sed command in backticks is returned."""
        spec = "## Read only these\n\n`sed -n 127,153p scripts/local-coder/spec_check.py`\n"
        assert read_sections.commands(spec) == (
            "sed -n 127,153p scripts/local-coder/spec_check.py",
        )

    def test_single_quoted_command(self) -> None:
        """One cat command in backticks is returned."""
        spec = "## Read only these\n\n`cat src/mutate.py`\n"
        assert read_sections.commands(spec) == ("cat src/mutate.py",)


class TestTwoOnOneLine:
    """Test two quoted commands on the same line."""

    def test_two_commands_one_line(self) -> None:
        """Two backtick-quoted commands on one line both appear."""
        spec = "## Read only these\n\n`sed -n 1,10p a.py` `grep foo b.py`\n"
        assert read_sections.commands(spec) == (
            "sed -n 1,10p a.py",
            "grep foo b.py",
        )


class TestIndentedBullet:
    """Test an indented bullet list item."""

    def test_indented_bullet(self) -> None:
        """A bullet item with a backtick command is extracted."""
        spec = "## Read only these\n\n  - `cat src/worker.py`\n"
        assert read_sections.commands(spec) == ("cat src/worker.py",)


class TestProseOutside:
    """Test prose text outside the command section."""

    def test_prose_ignored(self) -> None:
        """Backtick prose outside the section is not extracted."""
        spec = "# Some heading\n\n`not a command`\n\n## Read only these\n\n`cat file.py`\n"
        assert read_sections.commands(spec) == ("cat file.py",)


class TestOtherHeadings:
    """Test that other headings end the section."""

    def test_level1_heading_ends_section(self) -> None:
        """A level 1 heading ends the section."""
        spec = "## Read only these\n\n`cat a.py`\n\n# Another heading\n\n`cat b.py`\n"
        assert read_sections.commands(spec) == ("cat a.py",)

    def test_level2_heading_ends_section(self) -> None:
        """A level 2 heading ends the section."""
        spec = "## Read only these\n\n`cat a.py`\n\n## Another section\n\n`cat b.py`\n"
        assert read_sections.commands(spec) == ("cat a.py",)


class TestDuplicateSections:
    """Test duplicate sections separated by fenced examples."""

    def test_duplicate_sections_with_fence(self) -> None:
        """Two ## Read only these sections each contribute commands."""
        spec = (
            "## Read only these\n\n`cat a.py`\n\n"
            "```\n# fenced code block\n`ignored`\n```\n\n"
            "## Read only these\n\n`cat b.py`\n"
        )
        assert read_sections.commands(spec) == ("cat a.py", "cat b.py")


class TestUnclosedTicks:
    """Test unclosed backtick content."""

    def test_unclosed_ticks_ignored(self) -> None:
        """A backtick without closing pair is ignored."""
        spec = "## Read only these\n\n`cat a.py` `unclosed\n"
        assert read_sections.commands(spec) == ("cat a.py",)


class TestRepeatedReads:
    """Test repeated reads are kept."""

    def test_repeated_read(self) -> None:
        """Duplicate commands are kept in the result."""
        spec = "## Read only these\n\n`cat file.py` `cat file.py`\n"
        assert read_sections.commands(spec) == ("cat file.py", "cat file.py")


class TestEmptySpec:
    """Test an empty spec."""

    def test_empty_spec(self) -> None:
        """An empty string returns an empty tuple."""
        assert read_sections.commands("") == ()

    def test_no_section(self) -> None:
        """A spec without the section returns an empty tuple."""
        assert read_sections.commands("# Heading\n\nSome text\n") == ()
