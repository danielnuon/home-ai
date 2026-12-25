"""Tests for src/aiplatform/pipeline_engine/lead_notes.py."""

from unittest.mock import patch

import pytest

from aiplatform.pipeline_engine.lead_notes import (
    DOWN,
    LeadNotes,
)
from aiplatform.tool_server.identity import Identity
from aiplatform.tool_server.vault_tools import VaultToolError


def _make_identity(detail_level: str | None = "full") -> Identity:
    """Create an Identity with the given detail_level in extra."""
    extra: dict[str, str] = {}
    if detail_level is not None:
        extra["detail_level"] = detail_level
    return Identity(
        agent="test",
        profile="test",
        workspace="test",
        extra=extra,
    )


def _fake_call_factory(responses: dict) -> callable:
    """Return a fake call that records requests and returns made-up answers."""
    recorded: list[dict] = []

    def fake_call(path, request, *, timeout=5.0):
        recorded.append(request)
        base = responses.get(request.get("op", ""), {"ok": True})
        if "ok" not in base:
            base = {"ok": True, **base}
        return base

    fake_call.recorded = recorded  # type: ignore[attr-defined]
    return fake_call


class TestDue:
    """Tests for the due handler."""

    def test_two_items_become_four_keys(self):
        """Two items become the four keys, path included."""
        fake = _fake_call_factory(
            {
                "brain.today": {
                    "overdue": [
                        {
                            "title": "Fix roof",
                            "due": "2024-01-01",
                            "area": "home",
                            "cls": "public",
                            "rel": "projects/roof.md",
                        },
                        {
                            "title": "Fix fence",
                            "due": "2024-01-02",
                            "area": "yard",
                            "cls": "internal",
                            "rel": "projects/fence.md",
                        },
                    ],
                    "due_soon": [],
                    "waiting": [],
                }
            }
        )
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            result = LeadNotes().due(who, {})
        assert "about" in result
        assert "overdue" in result
        assert "due_soon" in result
        assert "waiting" in result
        assert len(result["overdue"]) == 2
        assert result["overdue"][0]["path"] == "public/projects/roof.md"
        assert result["overdue"][1]["path"] == "internal/projects/fence.md"

    def test_leaves_out_restricted_cls(self):
        """Leaves out an entry with cls: restricted."""
        fake = _fake_call_factory(
            {
                "brain.today": {
                    "overdue": [
                        {
                            "title": "Secret",
                            "due": "2024-01-01",
                            "area": "home",
                            "cls": "restricted",
                            "rel": "secret.md",
                        },
                    ],
                    "due_soon": [],
                    "waiting": [],
                }
            }
        )
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            result = LeadNotes().due(who, {})
        assert result["overdue"] == []

    def test_leaves_out_entry_without_title(self):
        """Leaves out one without a title."""
        fake = _fake_call_factory(
            {
                "brain.today": {
                    "overdue": [
                        {
                            "due": "2024-01-01",
                            "area": "home",
                            "cls": "public",
                            "rel": "no_title.md",
                        },
                    ],
                    "due_soon": [],
                    "waiting": [],
                }
            }
        )
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            result = LeadNotes().due(who, {})
        assert result["overdue"] == []

    def test_leaves_out_entry_that_is_a_number(self):
        """Leaves out one that is a number."""
        fake = _fake_call_factory(
            {
                "brain.today": {
                    "overdue": [42],
                    "due_soon": [],
                    "waiting": [],
                }
            }
        )
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            result = LeadNotes().due(who, {})
        assert result["overdue"] == []

    def test_missing_due_and_area_become_none(self):
        """An entry without due and area is listed with None for both."""
        fake = _fake_call_factory(
            {
                "brain.today": {
                    "overdue": [
                        {
                            "title": "No dates",
                            "cls": "public",
                            "rel": "no_dates.md",
                        },
                    ],
                    "due_soon": [],
                    "waiting": [],
                }
            }
        )
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            result = LeadNotes().due(who, {})
        assert len(result["overdue"]) == 1
        assert result["overdue"][0]["due"] is None
        assert result["overdue"][0]["area"] is None


class TestSearch:
    """Tests for the search handler."""

    def test_sends_exact_query(self):
        """Sends exactly {"op": "brain.search", "query": "roof"} for "  roof "."""
        fake = _fake_call_factory({"brain.search": {"ok": True, "hits": []}})
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            LeadNotes().search(who, {"query": "  roof "})
        assert fake.recorded == [{"op": "brain.search", "query": "roof"}]

    def test_500_char_query_cut_to_200(self):
        """A 500-character query is sent as 200."""
        fake = _fake_call_factory({"brain.search": {"ok": True, "hits": []}})
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            LeadNotes().search(who, {"query": "a" * 500})
        assert fake.recorded == [{"op": "brain.search", "query": "a" * 200}]

    def test_15_hits_become_10(self):
        """15 hits come back as 10."""
        hits = [
            {
                "title": f"Hit {i}",
                "cls": "public",
                "rel": f"file{i}.md",
                "snippet": f"snippet {i}",
            }
            for i in range(15)
        ]
        fake = _fake_call_factory({"brain.search": {"ok": True, "hits": hits}})
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            result = LeadNotes().search(who, {"query": "test"})
        assert len(result["hits"]) == 10

    def test_missing_query_raises(self):
        """A missing query raises and nothing is called."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            who = _make_identity()
            with pytest.raises(VaultToolError, match="query must be words to look for"):
                LeadNotes().search(who, {})
            assert mock_call.call_count == 0

    def test_blank_query_raises(self):
        """A blank query raises and nothing is called."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            who = _make_identity()
            with pytest.raises(VaultToolError, match="query must be words to look for"):
                LeadNotes().search(who, {"query": "   "})
            assert mock_call.call_count == 0

    def test_number_query_raises(self):
        """A number query raises and nothing is called."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            who = _make_identity()
            with pytest.raises(VaultToolError, match="query must be words to look for"):
                LeadNotes().search(who, {"query": 123})
            assert mock_call.call_count == 0

    def test_number_snippet_becomes_empty_string(self):
        """A snippet that is a number becomes an empty string."""
        hits = [
            {
                "title": "Hit 1",
                "cls": "public",
                "rel": "file1.md",
                "snippet": 42,
            }
        ]
        fake = _fake_call_factory({"brain.search": {"ok": True, "hits": hits}})
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            result = LeadNotes().search(who, {"query": "test"})
        assert result["hits"][0]["snippet"] == ""

    def test_restricted_hit_left_out(self):
        """A hit of class restricted is left out."""
        hits = [
            {
                "title": "Secret",
                "cls": "restricted",
                "rel": "secret.md",
                "snippet": "secret snippet",
            }
        ]
        fake = _fake_call_factory({"brain.search": {"ok": True, "hits": hits}})
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            result = LeadNotes().search(who, {"query": "test"})
        assert result["hits"] == []


class TestRead:
    """Tests for the read handler."""

    def test_sends_cls_and_rel(self):
        """Sends cls internal and rel projects/roof.md."""
        fake = _fake_call_factory(
            {
                "brain.note": {
                    "ok": True,
                    "title": "Roof",
                    "front": {"due": "2024-01-01"},
                    "body": "short body",
                }
            }
        )
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            LeadNotes().read(who, {"path": "internal/projects/roof.md"})
        assert fake.recorded == [{"op": "brain.note", "cls": "internal", "rel": "projects/roof.md"}]

    def test_9000_char_body_cut_to_8000(self):
        """A 9,000-character body comes back as 8,000 with cut True."""
        body = "x" * 9000
        fake = _fake_call_factory(
            {
                "brain.note": {
                    "ok": True,
                    "title": "Roof",
                    "front": {"due": "2024-01-01"},
                    "body": body,
                }
            }
        )
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            result = LeadNotes().read(who, {"path": "internal/projects/roof.md"})
        assert result["text"] == body[:8000]
        assert result["cut"] is True

    def test_short_body_not_cut(self):
        """A short one with cut False."""
        fake = _fake_call_factory(
            {
                "brain.note": {
                    "ok": True,
                    "title": "Roof",
                    "front": {"due": "2024-01-01"},
                    "body": "short",
                }
            }
        )
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            result = LeadNotes().read(who, {"path": "internal/projects/roof.md"})
        assert result["cut"] is False

    def test_front_keeps_due_drops_number(self):
        """Front keeps due and drops a value that is a number."""
        fake = _fake_call_factory(
            {
                "brain.note": {
                    "ok": True,
                    "title": "Roof",
                    "front": {"due": "2024-01-01", "priority": 42},
                    "body": "body",
                }
            }
        )
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            result = LeadNotes().read(who, {"path": "internal/projects/roof.md"})
        assert result["front"] == {"due": "2024-01-01"}

    def test_refuses_restricted_a_md(self):
        """Refuses restricted/a.md and nothing is called."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            who = _make_identity()
            with pytest.raises(VaultToolError):
                LeadNotes().read(who, {"path": "restricted/a.md"})
            assert mock_call.call_count == 0

    def test_refuses_internal_no_slash(self):
        """Refuses internal and nothing is called."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            who = _make_identity()
            with pytest.raises(VaultToolError):
                LeadNotes().read(who, {"path": "internal"})
            assert mock_call.call_count == 0

    def test_refuses_internal_trailing_slash(self):
        """Refuses internal/ and nothing is called."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            who = _make_identity()
            with pytest.raises(VaultToolError):
                LeadNotes().read(who, {"path": "internal/"})
            assert mock_call.call_count == 0

    def test_refuses_etc_passwd(self):
        """Refuses /etc/passwd and nothing is called."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            who = _make_identity()
            with pytest.raises(VaultToolError):
                LeadNotes().read(who, {"path": "/etc/passwd"})
            assert mock_call.call_count == 0

    def test_refuses_empty_string(self):
        """Refuses "" and nothing is called."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            who = _make_identity()
            with pytest.raises(VaultToolError):
                LeadNotes().read(who, {"path": ""})
            assert mock_call.call_count == 0

    def test_refuses_number_path(self):
        """Refuses a number and nothing is called."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            who = _make_identity()
            with pytest.raises(VaultToolError):
                LeadNotes().read(who, {"path": 123})
            assert mock_call.call_count == 0

    def test_read_never_sends_proof(self):
        """Read never sends a proof key: the recorded request has exactly op, cls and rel."""
        fake = _fake_call_factory(
            {
                "brain.note": {
                    "ok": True,
                    "title": "Roof",
                    "front": {"due": "2024-01-01"},
                    "body": "short body",
                }
            }
        )
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            LeadNotes().read(who, {"path": "internal/projects/roof.md"})
        assert set(fake.recorded[0].keys()) == {"op", "cls", "rel"}


class TestDetailLevel:
    """Tests for detail_level restriction."""

    @pytest.mark.parametrize("handler_name", ["due", "search", "read"])
    def test_summary_detail_level_raises(self, handler_name):
        """detail_level summary raises and nothing is called."""
        fake = _fake_call_factory({})
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity(detail_level="summary")
            ln = LeadNotes()
            if handler_name == "due":
                with pytest.raises(VaultToolError, match="Notes are only shown in Brain"):
                    ln.due(who, {})
            elif handler_name == "search":
                with pytest.raises(VaultToolError, match="Notes are only shown in Brain"):
                    ln.search(who, {"query": "test"})
            elif handler_name == "read":
                with pytest.raises(VaultToolError, match="Notes are only shown in Brain"):
                    ln.read(who, {"path": "public/a.md"})
            assert fake.recorded == []


class TestCallErrors:
    """Tests for call error handling."""

    def test_os_error_becomes_down(self):
        """Call raising OSError becomes VaultToolError with DOWN text."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            mock_call.side_effect = OSError("secret-path")
            who = _make_identity()
            with pytest.raises(VaultToolError) as exc_info:
                LeadNotes().due(who, {})
            exc = exc_info.value
            assert str(exc) == DOWN
            assert exc.__cause__ is None
            assert exc.__suppress_context__ is True

    def test_value_error_becomes_down(self):
        """Call raising ValueError becomes VaultToolError with DOWN text."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            mock_call.side_effect = ValueError("secret-path")
            who = _make_identity()
            with pytest.raises(VaultToolError) as exc_info:
                LeadNotes().due(who, {})
            exc = exc_info.value
            assert str(exc) == DOWN
            assert exc.__cause__ is None
            assert exc.__suppress_context__ is True

    def test_ok_false_becomes_down(self):
        """An answer {"ok": False, ...} becomes VaultToolError with DOWN text."""
        fake = _fake_call_factory({"brain.today": {"ok": False, "message": "secret-path"}})
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            with pytest.raises(VaultToolError) as exc_info:
                LeadNotes().due(who, {})
            exc = exc_info.value
            assert str(exc) == DOWN
            assert exc.__cause__ is None
            assert exc.__suppress_context__ is True

    def test_search_os_error_becomes_down(self):
        """Call raising OSError in search becomes VaultToolError with DOWN text."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            mock_call.side_effect = OSError("secret-path")
            who = _make_identity()
            with pytest.raises(VaultToolError) as exc_info:
                LeadNotes().search(who, {"query": "test"})
            exc = exc_info.value
            assert str(exc) == DOWN
            assert exc.__cause__ is None
            assert exc.__suppress_context__ is True

    def test_search_ok_false_becomes_down(self):
        """An answer {"ok": False, ...} in search becomes VaultToolError with DOWN text."""
        fake = _fake_call_factory({"brain.search": {"ok": False, "message": "secret-path"}})
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            with pytest.raises(VaultToolError) as exc_info:
                LeadNotes().search(who, {"query": "test"})
            exc = exc_info.value
            assert str(exc) == DOWN
            assert exc.__cause__ is None
            assert exc.__suppress_context__ is True

    def test_read_os_error_becomes_down(self):
        """Call raising OSError in read becomes VaultToolError with DOWN text."""
        with patch("aiplatform.pipeline_engine.lead_notes.call") as mock_call:
            mock_call.side_effect = OSError("secret-path")
            who = _make_identity()
            with pytest.raises(VaultToolError) as exc_info:
                LeadNotes().read(who, {"path": "public/a.md"})
            exc = exc_info.value
            assert str(exc) == DOWN
            assert exc.__cause__ is None
            assert exc.__suppress_context__ is True

    def test_read_ok_false_becomes_down(self):
        """An answer {"ok": False, ...} in read becomes VaultToolError with DOWN text."""
        fake = _fake_call_factory({"brain.note": {"ok": False, "message": "secret-path"}})
        with patch("aiplatform.pipeline_engine.lead_notes.call", fake):
            who = _make_identity()
            with pytest.raises(VaultToolError) as exc_info:
                LeadNotes().read(who, {"path": "public/a.md"})
            exc = exc_info.value
            assert str(exc) == DOWN
            assert exc.__cause__ is None
            assert exc.__suppress_context__ is True


class TestHandlers:
    """Tests for the handlers mapping."""

    def test_exactly_three_names(self):
        """set(LeadNotes().handlers()) is exactly the three names."""
        ln = LeadNotes()
        handlers = set(ln.handlers())
        assert handlers == {"notes.list", "notes.search", "notes.read"}
