"""Tests for pipeline.status build report integration (spec ad2-build-tool)."""

from collections.abc import Callable

from aiplatform.pipeline_engine.build_view import (
    BuildReport,
    BuildRequest,
    BuildTask,
)
from aiplatform.pipeline_engine.standin import StandInOptions, build_standin
from aiplatform.pipeline_engine.tools import LEADS, identity_for

REPORT = BuildReport(
    updated="2026-01-01T00:00:00Z",
    workers=3,
    counts={"running": 2, "waiting": 5},
    tasks=(
        BuildTask(id="T-1", title="First task", state="running"),
        BuildTask(id="T-2", title="Second task", state="waiting"),
    ),
    requests=(BuildRequest(id="R-1", title="First request", state="open"),),
    phases=(("name", "phase1", "note"),),
    now="step1",
    next_up=("step2",),
)


def _make_engine(
    build: Callable[[], BuildReport] | None = None,
) -> tuple:
    """Build the stand-in engine and return (parts, session, thread_id)."""
    parts = build_standin(StandInOptions(build=build))
    thread_id = parts.store.open_thread("atlas", "test")
    session = parts.store.lead_session(thread_id, "full", "web")
    return parts, session, thread_id


def _make_summary_engine(
    build: Callable[[], BuildReport] | None = None,
) -> tuple:
    """Build the stand-in engine with summary detail level."""
    parts = build_standin(StandInOptions(build=build))
    thread_id = parts.store.open_thread("atlas", "test")
    session = parts.store.lead_session(thread_id, "summary", "web")
    return parts, session, thread_id


class TestPipelineStatusBuild:
    """Tests for pipeline.status with build report."""

    def test_no_args_gives_overview(self) -> None:
        """No arguments give the overview."""
        parts, session, thread_id = _make_engine(build=lambda: REPORT)
        who = identity_for(LEADS["atlas"], session, parts.store.thread(thread_id))
        result = parts.tools.call(who, "pipeline.status", {})
        assert result["status"] == "ok"
        assert "counts" in result["result"]
        assert "being built" in result["result"]["counts"]

    def test_view_item_with_id(self) -> None:
        """View 'item' with an id gives that task."""
        parts, session, thread_id = _make_engine(build=lambda: REPORT)
        who = identity_for(LEADS["atlas"], session, parts.store.thread(thread_id))
        result = parts.tools.call(who, "pipeline.status", {"view": "item", "item": "T-1"})
        assert result["status"] == "ok"
        assert result["result"]["found"] is not None
        assert result["result"]["found"]["id"] == "T-1"

    def test_unknown_view_gives_not_ok(self) -> None:
        """An unknown view gives a status that is not 'ok'."""
        parts, session, thread_id = _make_engine(build=lambda: REPORT)
        who = identity_for(LEADS["atlas"], session, parts.store.thread(thread_id))
        result = parts.tools.call(who, "pipeline.status", {"view": "unknown"})
        assert result["status"] != "ok"

    def test_summary_level_gets_counts_no_title(self) -> None:
        """A session at detail level 'summary' gets counts and no title."""
        parts, session, thread_id = _make_summary_engine(build=lambda: REPORT)
        who = identity_for(LEADS["atlas"], session, parts.store.thread(thread_id))
        result = parts.tools.call(who, "pipeline.status", {})
        assert result["status"] == "ok"
        assert "counts" in result["result"]
        assert "title" not in result["result"]

    def test_without_build_raises_error(self) -> None:
        """Without build the call is not 'ok' and the engine still starts."""
        parts, session, thread_id = _make_engine(build=None)
        who = identity_for(LEADS["atlas"], session, parts.store.thread(thread_id))
        result = parts.tools.call(who, "pipeline.status", {})
        assert result["status"] != "ok"

    def test_report_read_on_every_call(self) -> None:
        """The report is read again on every call (a counter in the callable)."""
        call_count = 0

        def counting_build() -> BuildReport:
            nonlocal call_count
            call_count += 1
            return REPORT

        parts, session, thread_id = _make_engine(build=counting_build)
        who = identity_for(LEADS["atlas"], session, parts.store.thread(thread_id))

        parts.tools.call(who, "pipeline.status", {})
        assert call_count == 1

        parts.tools.call(who, "pipeline.status", {})
        assert call_count == 2

    def test_local_options_build_is_none(self) -> None:
        """LocalOptions(data_dir=tmp_path).build is None."""
        from pathlib import Path

        from aiplatform.pipeline_engine.local import LocalOptions

        opts = LocalOptions(data_dir=Path("/tmp"))
        assert opts.build is None
