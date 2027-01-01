"""Tests for the WORDS and CHANGES updates in steps.py (task stw1-step-words)."""

from typing import Any

from aiplatform.pipeline_engine.steps import CHANGES, OTHER, WORDS, step_view
from aiplatform.pipeline_engine.store import Turn


def _turn(**overrides: Any) -> Turn:
    """Build a Turn with made-up defaults, merged with overrides."""
    defaults: dict[str, Any] = {
        "id": "t1",
        "thread_id": "th1",
        "session_id": "s1",
        "parent_id": "p1",
        "author": "tool",
        "front_end": "web",
        "detail_level": "full",
        "text": "{}",
        "tool": "directory.search",
        "state": "done",
        "time": "2024-01-01T00:00:00",
    }
    defaults.update(overrides)
    return Turn(**defaults)


class TestPipelineStatusWords:
    """pipeline.status shows build-related words, never 'chats'."""

    def test_pipeline_status_running(self) -> None:
        """Running pipeline.status shows 'Checking the build'."""
        turn = _turn(tool="pipeline.status", state="streaming")
        view = step_view(turn)
        assert view["doing"] == "Checking the build"
        assert "chats" not in view["doing"]

    def test_pipeline_status_done(self) -> None:
        """Done pipeline.status shows 'Checked the build'."""
        turn = _turn(tool="pipeline.status", state="done")
        view = step_view(turn)
        assert view["done"] == "Checked the build"
        assert "chats" not in view["done"]


class TestNewToolWords:
    """calc.run and chats.search show their own words with look=True."""

    def test_calc_run_words(self) -> None:
        """calc.run shows correct doing and done words."""
        turn = _turn(tool="calc.run", state="streaming")
        view = step_view(turn)
        assert view["doing"] == "Working it out"
        assert view["look"] is True

        turn = _turn(tool="calc.run", state="done")
        view = step_view(turn)
        assert view["done"] == "Worked it out"
        assert view["look"] is True

    def test_chats_search_words(self) -> None:
        """chats.search shows correct doing and done words."""
        turn = _turn(tool="chats.search", state="streaming")
        view = step_view(turn)
        assert view["doing"] == "Searching your chats"
        assert view["look"] is True

        turn = _turn(tool="chats.search", state="done")
        view = step_view(turn)
        assert view["done"] == "Searched your chats"
        assert view["look"] is True


class TestPipelineStartWords:
    """pipeline.start shows build words and look=False."""

    def test_pipeline_start_words(self) -> None:
        """pipeline.start shows correct doing and done words."""
        turn = _turn(tool="pipeline.start", state="streaming")
        view = step_view(turn)
        assert view["doing"] == "Starting a build"
        assert view["look"] is False

        turn = _turn(tool="pipeline.start", state="done")
        view = step_view(turn)
        assert view["done"] == "Started a build"
        assert view["look"] is False


class TestNoOtherWords:
    """No tool in WORDS shows OTHER's words."""

    def test_no_words_tool_uses_other(self) -> None:
        """Every tool in WORDS uses its own words, not OTHER."""
        for tool_name in WORDS:
            turn = _turn(tool=tool_name, state="done")
            view = step_view(turn)
            assert view["doing"] != OTHER[0], f"{tool_name} showed OTHER doing"
            assert view["done"] != OTHER[1], f"{tool_name} showed OTHER done"


class TestChangesSubset:
    """Every key in CHANGES is in WORDS."""

    def test_changes_in_words(self) -> None:
        """All CHANGES tools are in WORDS."""
        for tool in CHANGES:
            assert tool in WORDS, f"{tool} is in CHANGES but not in WORDS"
