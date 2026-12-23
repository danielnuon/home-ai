"""Tests for unquote handling of doubled single quotes (YAML style)."""

import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None

tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def test_unquote_single_quoted_doubled():
    """Single-quoted values: '' inside becomes '."""
    assert tq.unquote("'it''s'") == "it's"
    assert tq.unquote("'a'''") == "a'"
    assert tq.unquote("''") == ""


def test_unquote_double_quoted_unchanged():
    """Double-quoted values keep '' as-is."""
    assert tq.unquote("\"it''s\"") == "it''s"


def test_unquote_unquoted_unchanged():
    """Unquoted values are returned unchanged."""
    assert tq.unquote("it''s") == "it''s"


def test_parse_front_single_quoted_list():
    """parse_front handles single-quoted doubled quotes in list items."""
    text = """---
checks:
  - 'grep -q ''a: b'' x.py'
---
# Title

Body.
"""
    result = tq.parse_front(text)
    assert result["checks"] == ["grep -q 'a: b' x.py"]
