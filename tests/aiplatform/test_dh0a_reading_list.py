"""Tests for prompt_inputs.reading_list."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
prompt_inputs = __import__("importlib").import_module("prompt_inputs")


def _make_spec(sections: list[tuple[str, list[str]]]) -> str:
    """Build a spec string from sections of heading and lines."""
    parts: list[str] = []
    for heading, lines in sections:
        parts.append(f"## {heading}")
        parts.extend(lines)
        parts.append("")
    return "\n".join(parts)


class TestBasicParsing:
    """Basic parsing of sed -n range commands."""

    def test_single_command_no_quotes(self):
        """One sed command without quotes."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 127,152p scripts/local-coder/spec_check.py`",
                    ],
                ),
            ]
        )
        assert prompt_inputs.reading_list(spec) == (
            ("scripts/local-coder/spec_check.py", 127, 152),
        )

    def test_single_command_with_quotes(self):
        """One sed command with single quotes around range."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n '127,152p' scripts/local-coder/spec_check.py`",
                    ],
                ),
            ]
        )
        assert prompt_inputs.reading_list(spec) == (
            ("scripts/local-coder/spec_check.py", 127, 152),
        )

    def test_multiple_commands(self):
        """Multiple commands in one section."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 127,152p scripts/local-coder/spec_check.py`",
                        "- `sed -n '701,714p' scripts/local-coder/work_plan.py`",
                    ],
                ),
            ]
        )
        assert prompt_inputs.reading_list(spec) == (
            ("scripts/local-coder/spec_check.py", 127, 152),
            ("scripts/local-coder/work_plan.py", 701, 714),
        )

    def test_empty_section(self):
        """No commands in a Read only these section."""
        spec = _make_spec(
            [
                ("Read only these", []),
            ]
        )
        assert prompt_inputs.reading_list(spec) == ()


class TestRepeatedSections:
    """Reading list commands appearing in multiple sections."""

    def test_repeated_sections(self):
        """Same file read in two separate sections."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 1,10p scripts/local-coder/trim.py`",
                    ],
                ),
                (
                    "Some other heading",
                    [
                        "prose text",
                    ],
                ),
                (
                    "Read only these",
                    [
                        "- `sed -n 20,30p scripts/local-coder/trim.py`",
                    ],
                ),
            ]
        )
        assert prompt_inputs.reading_list(spec) == (
            ("scripts/local-coder/trim.py", 1, 10),
            ("scripts/local-coder/trim.py", 20, 30),
        )


class TestDuplicateReads:
    """Duplicate read entries."""

    def test_duplicate_entries(self):
        """Same command appears twice."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 1,10p scripts/local-coder/trim.py`",
                        "- `sed -n 1,10p scripts/local-coder/trim.py`",
                    ],
                ),
            ]
        )
        assert prompt_inputs.reading_list(spec) == (
            ("scripts/local-coder/trim.py", 1, 10),
            ("scripts/local-coder/trim.py", 1, 10),
        )


class TestEdgeCases:
    """Edge cases from the edge-cases catalog."""

    def test_crlf_line_endings(self):
        """Spec with CRLF line endings."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 1,10p scripts/local-coder/trim.py`",
                    ],
                ),
            ]
        ).replace("\n", "\r\n")
        assert prompt_inputs.reading_list(spec) == (("scripts/local-coder/trim.py", 1, 10),)

    def test_no_final_newline(self):
        """Spec without a trailing newline."""
        spec = "## Read only these\n- `sed -n 1,10p scripts/local-coder/trim.py`"
        assert prompt_inputs.reading_list(spec) == (("scripts/local-coder/trim.py", 1, 10),)

    def test_body_only_unrelated_prose(self):
        """Prose in Read only these section is ignored."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "This is just prose.",
                        "- `sed -n 1,10p scripts/local-coder/trim.py`",
                        "More prose.",
                    ],
                ),
            ]
        )
        assert prompt_inputs.reading_list(spec) == (("scripts/local-coder/trim.py", 1, 10),)

    def test_commands_outside_section(self):
        """Commands outside any Read only these section are ignored."""
        spec = _make_spec(
            [
                (
                    "Some heading",
                    [
                        "- `sed -n 1,10p scripts/local-coder/trim.py`",
                    ],
                ),
                (
                    "Read only these",
                    [
                        "- `sed -n 20,30p scripts/local-coder/trim.py`",
                    ],
                ),
            ]
        )
        assert prompt_inputs.reading_list(spec) == (("scripts/local-coder/trim.py", 20, 30),)


class TestRefused:
    """Commands that must be refused."""

    def test_reversed_range(self):
        """A > B should raise ValueError."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 10,1p scripts/local-coder/trim.py`",
                    ],
                ),
            ]
        )
        with pytest.raises(ValueError):
            prompt_inputs.reading_list(spec)

    def test_zero_line_number(self):
        """Line number 0 should raise ValueError."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 0,10p scripts/local-coder/trim.py`",
                    ],
                ),
            ]
        )
        with pytest.raises(ValueError):
            prompt_inputs.reading_list(spec)

    def test_extra_tokens(self):
        """Extra tokens after file path should raise ValueError."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 1,10p scripts/local-coder/trim.py extra`",
                    ],
                ),
            ]
        )
        with pytest.raises(ValueError):
            prompt_inputs.reading_list(spec)

    def test_parent_path(self):
        """Parent directory path should raise ValueError."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 1,10p ../scripts/local-coder/trim.py`",
                    ],
                ),
            ]
        )
        with pytest.raises(ValueError):
            prompt_inputs.reading_list(spec)

    def test_absolute_path(self):
        """Absolute path should raise ValueError."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 1,10p /absolute/path/file.py`",
                    ],
                ),
            ]
        )
        with pytest.raises(ValueError):
            prompt_inputs.reading_list(spec)

    def test_extra_shell_instructions(self):
        """Extra shell instructions should raise ValueError."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 1,10p scripts/local-coder/trim.py && cat README`",
                    ],
                ),
            ]
        )
        with pytest.raises(ValueError):
            prompt_inputs.reading_list(spec)

    def test_malformed_sed_command(self):
        """Malformed sed command should raise ValueError."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 1,10`",
                    ],
                ),
            ]
        )
        with pytest.raises(ValueError):
            prompt_inputs.reading_list(spec)


class TestHigh9DigitValue:
    """High 9-digit line number values."""

    def test_max_9_digit(self):
        """Maximum 9-digit line number should be accepted."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 999999999,999999999p scripts/local-coder/trim.py`",
                    ],
                ),
            ]
        )
        assert prompt_inputs.reading_list(spec) == (
            ("scripts/local-coder/trim.py", 999999999, 999999999),
        )

    def test_10_digit_rejected(self):
        """10-digit line number should raise ValueError."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 1000000000,1000000001p scripts/local-coder/trim.py`",
                    ],
                ),
            ]
        )
        with pytest.raises(ValueError):
            prompt_inputs.reading_list(spec)


class TestInvalidPaths:
    """Invalid file paths."""

    def test_initial_hyphen(self):
        """Path component starting with hyphen."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 1,10p -file.py`",
                    ],
                ),
            ]
        )
        with pytest.raises(ValueError):
            prompt_inputs.reading_list(spec)

    def test_dot_component(self):
        """Single dot component."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 1,10p scripts/.local-coder/trim.py`",
                    ],
                ),
            ]
        )
        with pytest.raises(ValueError):
            prompt_inputs.reading_list(spec)

    def test_double_dot_component(self):
        """Double dot component."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `sed -n 1,10p scripts/..local-coder/trim.py`",
                    ],
                ),
            ]
        )
        with pytest.raises(ValueError):
            prompt_inputs.reading_list(spec)


class TestCatGrepIgnored:
    """cat and grep commands are ignored."""

    def test_cat_command_ignored(self):
        """cat command is ignored."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `cat scripts/local-coder/trim.py`",
                    ],
                ),
            ]
        )
        assert prompt_inputs.reading_list(spec) == ()

    def test_grep_command_ignored(self):
        """grep command is ignored."""
        spec = _make_spec(
            [
                (
                    "Read only these",
                    [
                        "- `grep -n foo scripts/local-coder/trim.py`",
                    ],
                ),
            ]
        )
        assert prompt_inputs.reading_list(spec) == ()
