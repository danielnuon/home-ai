"""Tests for filed_text in src/aiplatform/aivault/filing.py."""

import pytest

from aiplatform.aivault.filing import FilingError, filed_text
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import notes


def _capture_with_front_matter(kind: str, area: str, updated: str, extra: str = "") -> str:
    """Build a capture like Brain writes."""
    return (
        f"---\ntype: {kind}\narea: {area}\nupdated: {updated}{extra}\n---\n# Title\nBody text here."
    )


class TestSuccessfulFiling:
    """Happy-path tests for filed_text."""

    def test_task_with_due(self) -> None:
        """A capture like Brain writes filed as a task with a due date."""
        text = _capture_with_front_matter("task", "dev", "2026-01-15T10:30")
        result = filed_text(text, "task", "dev", "2026-02-01")
        expected = (
            "---\ntype: task\narea: dev\nstatus: active\ndue: 2026-02-01\n"
            "updated: 2026-01-15T10:30\n---\n# Title\nBody text here."
        )
        assert result == expected
        note = notes.parse_note(result, rel="notes/x.md", cls=DataClass.INTERNAL)
        assert note.type == "task"
        assert note.area == "dev"
        assert note.status == "active"
        assert note.due.isoformat() == "2026-02-01"

    def test_note_no_status_no_due(self) -> None:
        """Filed as a note: no status and no due line."""
        text = _capture_with_front_matter("note", "dev", "2026-01-15T10:30")
        result = filed_text(text, "note", "dev", "")
        expected = (
            "---\ntype: note\narea: dev\nupdated: 2026-01-15T10:30\n---\n# Title\nBody text here."
        )
        assert result == expected
        note = notes.parse_note(result, rel="notes/x.md", cls=DataClass.INTERNAL)
        assert note.type == "note"
        assert note.area == "dev"
        assert note.status is None
        assert note.due is None

    def test_project_no_date(self) -> None:
        """Filed as a project without a date: status: active, no due."""
        text = _capture_with_front_matter("project", "ops", "2026-01-15T10:30")
        result = filed_text(text, "project", "ops", "")
        expected = (
            "---\ntype: project\narea: ops\nstatus: active\n"
            "updated: 2026-01-15T10:30\n---\n# Title\nBody text here."
        )
        assert result == expected
        note = notes.parse_note(result, rel="notes/x.md", cls=DataClass.INTERNAL)
        assert note.type == "project"
        assert note.status == "active"
        assert note.due is None


class TestFrontMatterPreservation:
    """Tests that non-FILE_KEYS front matter lines are preserved."""

    def test_tags_and_aliases_preserved(self) -> None:
        """tags: with two items and aliases: x stay; old status and due are gone."""
        text = (
            "---\ntype: task\narea: dev\nstatus: done\ndue: 2026-01-01\n"
            "tags:\n  - item1\n  - item2\naliases: x\nupdated: 2026-01-15T10:30\n"
            "---\n# Title\nBody text here."
        )
        result = filed_text(text, "task", "dev", "2026-02-01")
        # status: done and due: 2026-01-01 should be removed
        # tags and aliases should stay
        assert "status: done" not in result
        assert "due: 2026-01-01" not in result
        assert "tags:" in result
        assert "  - item1" in result
        assert "  - item2" in result
        assert "aliases: x" in result
        # New front matter should have the right keys
        assert "type: task" in result
        assert "area: dev" in result
        assert "status: active" in result
        assert "due: 2026-02-01" in result


class TestNoFrontMatter:
    """Tests for captures without front matter."""

    def test_no_front_matter_keeps_all_body(self) -> None:
        """Text without front matter keeps every character of its body."""
        text = "# Title\nBody text here."
        result = filed_text(text, "note", "dev", "")
        # Should have new front matter, blank line, then the whole text
        assert "---\ntype: note\narea: dev\n---\n" in result
        assert "# Title\nBody text here." in result
        # The body should be exactly the original text
        parts = result.split("---\n", 2)
        body = parts[2]
        assert body == "# Title\nBody text here."

    def test_no_front_matter_with_dashes_in_body(self) -> None:
        """Body has a --- line, still keeps every character."""
        text = "# Title\nSome text\n---\nMore text."
        result = filed_text(text, "note", "dev", "")
        parts = result.split("---\n", 2)
        body = parts[2]
        assert body == "# Title\nSome text\n---\nMore text."


class TestCRLF:
    r"""Tests for \r\n handling."""

    def test_crlf_becomes_lf(self) -> None:
        r"""\r\n input gives a result without \r."""
        text = "---\ntype: task\narea: dev\n---\r\n# Title\r\nBody text.\r\n"
        result = filed_text(text, "task", "dev", "2026-02-01")
        assert "\r" not in result


class TestRefused:
    """Tests for refused filings with exact error messages."""

    def test_kind_idea(self) -> None:
        """Kind idea is not in FILE_FOLDERS."""
        text = "---\ntype: idea\narea: dev\n---\n# Title\nBody."
        with pytest.raises(FilingError, match=r"Pick note, task or project."):
            filed_text(text, "idea", "dev", "")

    def test_note_with_due(self) -> None:
        """A note with a due date is refused."""
        text = "---\ntype: note\narea: dev\n---\n# Title\nBody."
        with pytest.raises(FilingError, match=r"A note has no due date; make it a task."):
            filed_text(text, "note", "dev", "2026-02-01")

    @pytest.mark.parametrize(
        "due",
        [
            "2026-02-30",
            "2026-2-1",
            "20260201",
            "2026-W05-7",
            "tomorrow",
        ],
    )
    def test_invalid_due_dates(self, due: str) -> None:
        """Invalid due dates are refused."""
        text = "---\ntype: task\narea: dev\n---\n# Title\nBody."
        with pytest.raises(FilingError, match=r"The due date must be a real date."):
            filed_text(text, "task", "dev", due)

    def test_no_closing_front_matter(self) -> None:
        """Front matter with no closing --- line."""
        text = "---\ntype: task\narea: dev\n# Title\nBody."
        with pytest.raises(
            FilingError,
            match=r"The note's front matter can't be read. Fix it in your editor first.",
        ):
            filed_text(text, "task", "dev", "")

    def test_indented_line_under_known_key(self) -> None:
        """tags:, then area: x, then `  - y` must not become a tag."""
        text = "---\ntags:\narea: x\n  - y\n---\n# Title\nBody."
        with pytest.raises(
            FilingError,
            match=r"The note's front matter can't be read. Fix it in your editor first.",
        ):
            filed_text(text, "task", "dev", "")

    def test_too_long_after_filing(self) -> None:
        """A text one byte over MAX_NOTE_BYTES after filing."""
        # Create a body that is one byte over MAX_NOTE_BYTES after filing
        body = "x" * (notes.MAX_NOTE_BYTES + 1)
        text = f"---\ntype: note\narea: dev\n---\n{body}"
        with pytest.raises(
            FilingError,
            match=r"The note's front matter can't be read. Fix it in your editor first.",
        ):
            filed_text(text, "note", "dev", "")


class TestSecretSentinel:
    """Tests that secret-sentinel never leaks into error messages."""

    def test_secret_in_note_no_leak(self) -> None:
        """No message holds secret-sentinel when the note does."""
        text = "---\ntype: task\narea: dev\n---\n# Title\nBody with secret-sentinel."
        # This should succeed, no error
        result = filed_text(text, "task", "dev", "2026-02-01")
        assert "secret-sentinel" in result

    def test_secret_in_note_error_no_leak(self) -> None:
        """Error messages don't contain secret-sentinel."""
        text = "---\ntype: task\narea: dev\n---\n# Title\nBody with secret-sentinel."
        # Invalid date should raise, but message shouldn't contain secret-sentinel
        with pytest.raises(FilingError, match=r"The due date must be a real date.") as exc:
            filed_text(text, "task", "dev", "invalid-date")
        assert "secret-sentinel" not in str(exc.value)
        assert exc.value.__cause__ is None

    def test_secret_in_bad_front_matter_no_leak(self) -> None:
        """Error from bad front matter doesn't contain secret-sentinel."""
        # No closing --- should raise
        text_no_close = "---\ntype: task\narea: dev\n# Title\nBody with secret-sentinel."
        with pytest.raises(
            FilingError,
            match=r"The note's front matter can't be read. Fix it in your editor first.",
        ) as exc:
            filed_text(text_no_close, "task", "dev", "")
        assert "secret-sentinel" not in str(exc.value)
        assert exc.value.__cause__ is None
