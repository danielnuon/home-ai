"""Tests for build_view: task_row and answer implementations."""

import json

import pytest

from aiplatform.pipeline_engine.build_view import (
    PRIVATE_TITLE,
    STATE_WORDS,
    TEXT_CAP,
    VIEWS,
    BuildPhase,
    BuildReport,
    BuildRequest,
    BuildTask,
    answer,
    task_row,
)


def _task(  # noqa: PLR0913,PLR0917
    id: str = "t1",
    title: str = "Build the roof",
    state: str = "running",
    why: str = "Installing shingles",
    data_class: str = "public",
    updated: str = "2025-01-01T00:00:00",
) -> BuildTask:
    return BuildTask(
        id=id,
        title=title,
        state=state,
        why=why,
        data_class=data_class,
        updated=updated,
    )


def _request(
    id: str = "r1",
    title: str = "Roof requirements",
    state: str = "planning",
    note: str = "Needs approval",
) -> BuildRequest:
    return BuildRequest(id=id, title=title, state=state, note=note)


def _report(  # noqa: PLR0913,PLR0917
    tasks=None,
    requests=None,
    counts=None,
    problem: str = "",
    updated: str = "2025-01-01T00:00:00",
    stale: bool = False,
    workers: int = 3,
    phases=None,
    now: str = "",
    next_up: tuple = (),
) -> BuildReport:
    return BuildReport(
        problem=problem,
        updated=updated,
        stale=stale,
        workers=workers,
        counts=counts or {},
        tasks=tasks or (),
        requests=requests or (),
        phases=phases or (),
        now=now,
        next_up=next_up,
    )


# ── task_row ────────────────────────────────────────────────────────────────


class TestTaskRow:
    """Tests for the task_row function."""

    def test_public_task_keeps_title(self) -> None:
        """A public task keeps its title."""
        t = _task(title="Build the roof", data_class="public")
        row = task_row(t)
        assert row["title"] == "Build the roof"

    def test_restricted_gives_private_title(self) -> None:
        """A restricted task gets PRIVATE_TITLE and empty why."""
        t = _task(data_class="restricted")
        row = task_row(t)
        assert row["title"] == PRIVATE_TITLE
        assert row["why"] == ""

    def test_unknown_gives_private_title(self) -> None:
        """An unknown data_class task gets PRIVATE_TITLE and empty why."""
        t = _task(data_class="unknown")
        row = task_row(t)
        assert row["title"] == PRIVATE_TITLE
        assert row["why"] == ""

    def test_atlas_id_asked_by(self) -> None:
        """An id starting with atlas- is asked by Atlas."""
        t = _task(id="atlas-123")
        row = task_row(t)
        assert row["asked_by"] == "Atlas"

    def test_non_atlas_id_asked_by(self) -> None:
        """A non-atlas id is asked by Claude, Codex or the factory."""
        t = _task(id="t1")
        row = task_row(t)
        assert row["asked_by"] == "Claude, Codex or the factory"

    def test_title_with_newlines_and_long_text(self) -> None:
        """A title with newlines and 500 characters comes back on one line with 200."""
        long_title = "a\nb\n" + "x" * 500
        t = _task(title=long_title)
        row = task_row(t)
        assert "\n" not in row["title"]
        assert len(row["title"]) == TEXT_CAP

    def test_unknown_state_keeps_raw_state(self) -> None:
        """An unknown state stays as it is."""
        t = _task(state="mystery")
        row = task_row(t)
        assert row["state"] == "mystery"

    def test_known_state_gets_word(self) -> None:
        """A known state gets its STATE_WORDS mapping."""
        t = _task(state="running")
        row = task_row(t)
        assert row["state"] == STATE_WORDS["running"]

    def test_title_and_why_cleaned(self) -> None:
        """Title and why are put on one line and cut."""
        t = _task(title="a\nb", why="c\nd")
        row = task_row(t)
        assert row["title"] == "a b"
        assert row["why"] == "c d"

    def test_all_keys_present(self) -> None:
        """The row has all expected keys."""
        t = _task()
        row = task_row(t)
        assert set(row.keys()) == {"id", "title", "state", "why", "asked_by", "updated"}


# ── overview ────────────────────────────────────────────────────────────────


class TestOverview:
    """Tests for the overview view."""

    def test_counts_dict(self) -> None:
        """One task in every state gives the exact counts dict."""
        tasks = [
            _task(id=f"t{i}", state=st)
            for i, st in enumerate(["running", "pending", "review", "blocked"])
        ]
        report = _report(
            tasks=tasks, counts=dict.fromkeys(["running", "pending", "review", "blocked"], 1)
        )
        result = answer(report, "overview")
        # counts should have STATE_WORDS text as keys for states that have tasks
        assert result["counts"]["being built"] == 1
        assert result["counts"]["waiting to start"] == 1
        assert result["counts"]["built, waits for Claude or Codex to check it"] == 1
        assert result["counts"]["stuck: it failed or is on hold"] == 1
        # done, cancelled, superseded should not be in counts
        assert "finished" not in result["counts"]
        assert "cancelled" not in result["counts"]
        assert "replaced by smaller tasks" not in result["counts"]

    def test_one_running_row(self) -> None:
        """The running list has one row for the running task."""
        tasks = [_task(state="running")]
        report = _report(tasks=tasks)
        result = answer(report, "overview")
        assert len(result["running"]) == 1

    def test_stuck_count(self) -> None:
        """One blocked task counts once, under the words for stuck work."""
        tasks = [_task(state="blocked")]
        report = _report(tasks=tasks, counts={"blocked": 1})
        result = answer(report, "overview")
        assert result["counts"] == {"stuck: it failed or is on hold": 1}

    def test_needs_owner_only_wait_owner(self) -> None:
        """Only the wait_owner request appears in needs_owner."""
        reqs = [
            _request(id="r1", state="wait_owner"),
            _request(id="r2", state="building"),
        ]
        report = _report(requests=reqs)
        result = answer(report, "overview")
        assert len(result["needs_owner"]) == 1
        assert result["needs_owner"][0]["id"] == "r1"

    def test_no_private_task_title_in_counts(self) -> None:
        """No key holds a private task's title."""
        tasks = [_task(data_class="restricted")]
        report = _report(tasks=tasks)
        result = answer(report, "overview")
        for key in result["counts"]:
            assert PRIVATE_TITLE not in key


# ── list views ──────────────────────────────────────────────────────────────


class TestListViews:
    """Tests for running, waiting, review, problems list views."""

    def test_running_shows_only_running(self) -> None:
        """The running view shows only running tasks."""
        tasks = [_task(state="running"), _task(state="pending")]
        report = _report(tasks=tasks)
        result = answer(report, "running")
        assert len(result["tasks"]) == 1
        assert result["tasks"][0]["state"] == STATE_WORDS["running"]

    def test_waiting_shows_only_pending(self) -> None:
        """The waiting view shows only pending tasks."""
        tasks = [_task(state="pending"), _task(state="running")]
        report = _report(tasks=tasks)
        result = answer(report, "waiting")
        assert len(result["tasks"]) == 1
        assert result["tasks"][0]["state"] == STATE_WORDS["pending"]

    def test_review_shows_only_review(self) -> None:
        """The review view shows only review tasks."""
        tasks = [_task(state="review"), _task(state="blocked")]
        report = _report(tasks=tasks)
        result = answer(report, "review")
        assert len(result["tasks"]) == 1

    def test_problems_shows_only_blocked(self) -> None:
        """The problems view shows only blocked tasks."""
        tasks = [_task(state="blocked"), _task(state="pending")]
        report = _report(tasks=tasks)
        result = answer(report, "problems")
        assert len(result["tasks"]) == 1

    def test_15_waiting_gives_12_rows_of_15(self) -> None:
        """15 waiting tasks give 12 rows and say there are 15."""
        tasks = [_task(id=f"w{i}", state="pending") for i in range(15)]
        report = _report(tasks=tasks)
        result = answer(report, "waiting")
        assert len(result["tasks"]) == 12
        assert result["size"].startswith("15 in all, waiting to start. Only the 12 ")


# ── item ────────────────────────────────────────────────────────────────────


class TestItem:
    """Tests for the item view."""

    def test_request_id_gives_request_and_its_tasks(self) -> None:
        """A request id gives the request and its '<id>-...' tasks."""
        req = _request(id="r1")
        tasks = [
            _task(id="r1-a"),
            _task(id="r1-b"),
            _task(id="r1x-1"),  # should NOT match
        ]
        report = _report(requests=[req], tasks=tasks)
        result = answer(report, "item", item="r1")
        assert result["found"]["id"] == "r1"
        assert len(result["tasks"]) == 2
        ids = [t["id"] for t in result["tasks"]]
        assert "r1-a" in ids
        assert "r1-b" in ids
        assert "r1x-1" not in ids

    def test_task_id_gives_the_task(self) -> None:
        """A task id gives the task."""
        t = _task(id="t1")
        report = _report(tasks=[t])
        result = answer(report, "item", item="t1")
        assert result["found"]["id"] == "t1"

    def test_unknown_id_gives_found_none(self) -> None:
        """An unknown id gives found None and no tasks."""
        report = _report()
        result = answer(report, "item", item="unknown")
        assert result["found"] is None
        assert result["tasks"] == []


# ── problem ─────────────────────────────────────────────────────────────────


class TestProblem:
    """Tests for the problem field behavior."""

    def test_overview_with_problem_has_limited_keys(self) -> None:
        """With problem set, overview has only its head and the problem."""
        report = _report(problem="Something broke")
        result = answer(report, "overview")
        assert set(result.keys()) == {"view", "as_of", "stale", "notice", "problem"}

    def test_plan_with_problem_still_has_phases(self) -> None:
        """With problem set, plan still has the phases."""
        report = _report(problem="Something broke", phases=[])
        result = answer(report, "plan")
        assert "problem" in result
        assert "phases" in result


# ── ValueError ──────────────────────────────────────────────────────────────


class TestValueError:
    """Tests for ValueError raising."""

    def test_unknown_view_raises(self) -> None:
        """An unknown view raises ValueError."""
        report = _report()
        with pytest.raises(ValueError, match="unknown view"):
            answer(report, "nonexistent")

    def test_item_with_empty_string_raises(self) -> None:
        """Item with "" raises ValueError."""
        report = _report()
        with pytest.raises(ValueError, match="needs an id"):
            answer(report, "item", item="")


# ── json.dumps ──────────────────────────────────────────────────────────────


class TestJsonDumps:
    """Every answer passes json.dumps."""

    @pytest.mark.parametrize("view", VIEWS)
    def test_all_views_json_serializable(self, view: str) -> None:
        """Every answer passes json.dumps."""
        report = _report(
            tasks=[_task(state="running"), _task(state="pending")],
            requests=[_request(state="wait_owner")],
            counts={"running": 1, "pending": 1},
            phases=[BuildPhase(name="build", state="done")],
            now="build",
            next_up=("test",),
        )
        result = answer(report, view, item="t1") if view == "item" else answer(report, view)
        json.dumps(result)
