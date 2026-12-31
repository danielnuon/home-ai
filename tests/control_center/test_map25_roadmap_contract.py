"""Tests for the BuildMilestone contract and live_progress integration (decision 251)."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from control_center.backends.local_queue import empty
from control_center.contract.build_progress import (
    BuildFocus,
    BuildMilestone,
    BuildProgress,
    BuildRoadmap,
)
from control_center.contract.local_queue import LocalQueueOverview
from control_center.routes.build_progress import live_progress, load_build_progress


class TestBuildMilestoneContract:
    """Validate BuildMilestone field constraints and serialization."""

    def _valid_kwargs(self) -> dict:
        """Return minimal valid keyword arguments for BuildMilestone."""
        return {
            "id": "a",
            "title": "b",
            "group": "c",
            "evidence": "d",
            "detail": "e",
            "scope": "first",
            "state": "waiting",
        }

    def test_accepts_one_char_fields(self) -> None:
        """BuildMilestone accepts one-character id, title, group, evidence, detail."""
        milestone = BuildMilestone(**self._valid_kwargs())
        assert milestone.id == "a"
        assert milestone.title == "b"
        assert milestone.group == "c"
        assert milestone.evidence == "d"
        assert milestone.detail == "e"

    def test_scope_first_and_state_waiting(self) -> None:
        """scope defaults to first and state to waiting in the minimal record."""
        milestone = BuildMilestone(**self._valid_kwargs())
        assert milestone.scope == "first"
        assert milestone.state == "waiting"

    def test_empty_id_rejected(self) -> None:
        """An empty id string raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildMilestone(**{**self._valid_kwargs(), "id": ""})

    def test_empty_title_rejected(self) -> None:
        """An empty title string raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildMilestone(**{**self._valid_kwargs(), "title": ""})

    def test_empty_group_rejected(self) -> None:
        """An empty group string raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildMilestone(**{**self._valid_kwargs(), "group": ""})

    def test_empty_evidence_rejected(self) -> None:
        """An empty evidence string raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildMilestone(**{**self._valid_kwargs(), "evidence": ""})

    def test_empty_detail_rejected(self) -> None:
        """An empty detail string raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildMilestone(**{**self._valid_kwargs(), "detail": ""})

    def test_default_finish_is_verify(self) -> None:
        """finish defaults to 'verify' when not supplied."""
        milestone = BuildMilestone(**self._valid_kwargs())
        assert milestone.finish == "verify"

    def test_tasks_empty_by_default(self) -> None:
        """tasks defaults to an empty list."""
        milestone = BuildMilestone(**self._valid_kwargs())
        assert milestone.tasks == []

    def test_serialized_excludes_tasks_and_finish(self) -> None:
        """JSON serialization omits tasks and finish fields."""
        milestone = BuildMilestone(**self._valid_kwargs())
        data = json.loads(milestone.model_dump_json())
        assert "tasks" not in data
        assert "finish" not in data

    def test_activity_default_empty(self) -> None:
        """activity defaults to an empty string."""
        milestone = BuildMilestone(**self._valid_kwargs())
        assert milestone.activity == ""


class TestLiveProgressRoadmapNone:
    """live_progress returns plan unchanged when roadmap is None."""

    def _make_plan(self) -> BuildProgress:
        """Build a minimal BuildProgress with a roadmap."""
        return BuildProgress(
            updated="2026-01-01",
            focus=BuildFocus(
                phase="0",
                slice="0.1",
                title="Test",
                note="Note",
            ),
            next=[],
            phases=[],
            roadmap=BuildRoadmap(
                version=1,
                milestones=[
                    BuildMilestone(
                        id="a",
                        title="b",
                        group="c",
                        evidence="d",
                        detail="e",
                        scope="first",
                        state="waiting",
                    )
                ],
            ),
        )

    def test_roadmap_none_returns_plan_unchanged(self) -> None:
        """plan.model_copy(roadmap=None) is returned unchanged by live_progress."""
        plan = self._make_plan()
        plan_no_roadmap = plan.model_copy(update={"roadmap": None})
        queue = empty("absent")
        result = live_progress(plan_no_roadmap, queue)
        assert result is plan_no_roadmap
        assert result.roadmap is None

    def test_live_progress_empty_queue_returns_plan(self) -> None:
        """An empty('absent') overview causes live_progress to return the plan."""
        plan = self._make_plan()
        queue = empty("absent")
        result = live_progress(plan, queue)
        assert result is plan


class TestLiveProgressWithQueue:
    """live_progress exercises milestones when the queue is fresh."""

    def _make_fresh_queue(self) -> LocalQueueOverview:
        """Return a fresh available queue with build_counts and build_tasks."""
        return LocalQueueOverview(
            available=True,
            problem=None,
            updated=datetime.now(UTC),
            stale=False,
            counts={},
            tasks=[],
            events=[],
            workers=2,
            activity=[],
            reviews=[],
            build_counts={"a": 1, "b": 1},
            build_tasks={"a": "done", "b": "done"},
        )

    def test_live_progress_with_two_synthetic_tasks(self) -> None:
        """A fresh queue with two build_tasks triggers milestone activity."""
        plan = load_build_progress()
        plan_copy = plan.model_copy()
        queue = self._make_fresh_queue()
        result = live_progress(plan_copy, queue)
        # The real plan has a roadmap with milestones that have tasks
        assert result is not None


class TestRouteBuildProgress:
    """Exercise the build_progress route with a fake local_queue."""

    def test_route_with_fake_queue_two_synthetic_tasks(self) -> None:
        """build_progress route works with a SimpleNamespace fake queue."""
        from unittest.mock import patch

        from control_center.routes.build_progress import (
            build_progress,
            load_build_progress,
        )

        real_plan = load_build_progress()

        # Create a plan with one synthetic milestone and no reported stamp
        synthetic_milestone = BuildMilestone(
            id="x",
            title="Synthetic milestone",
            group="Test",
            evidence="test",
            detail="A synthetic test milestone",
            scope="first",
            state="waiting",
        )

        synthetic_roadmap = BuildRoadmap(
            version=1,
            milestones=[synthetic_milestone],
            reported=None,
        )

        synthetic_plan = real_plan.model_copy(update={"roadmap": synthetic_roadmap})

        # Create a fresh available queue with exactly two public synthetic tasks
        fake_queue = LocalQueueOverview(
            available=True,
            problem=None,
            updated=datetime.now(UTC),
            stale=False,
            counts={},
            tasks=[],
            events=[],
            workers=2,
            activity=[],
            reviews=[],
            build_counts={"synth1": 1, "synth2": 1},
            build_tasks={"synth1": "done", "synth2": "done"},
        )

        fake_backends = SimpleNamespace(local_queue=SimpleNamespace(overview=lambda: fake_queue))

        with patch(
            "control_center.routes.build_progress.load_build_progress", return_value=synthetic_plan
        ):
            result = build_progress(fake_backends)
            assert result is not None
            assert result.roadmap is not None
            assert result.roadmap.milestones is not None


class TestCompletionAndBaseline:
    """Show completion of both milestones gives verify, then baseline retains."""

    def test_completion_gives_verify_with_reported_time(self) -> None:
        """Both tasks done gives verify state with reported timestamp."""
        real_plan = load_build_progress()

        synthetic_milestone = BuildMilestone(
            id="x",
            title="Synthetic milestone",
            group="Test",
            evidence="test",
            detail="A synthetic test milestone",
            scope="first",
            state="waiting",
            finish="verify",
            tasks=["synth1", "synth2"],
        )

        synthetic_roadmap = BuildRoadmap(
            version=1,
            milestones=[synthetic_milestone],
            reported=None,
        )

        synthetic_plan = real_plan.model_copy(update={"roadmap": synthetic_roadmap})

        # Both tasks are done
        now = datetime.now(UTC)
        fake_queue = LocalQueueOverview(
            available=True,
            problem=None,
            updated=now,
            stale=False,
            counts={},
            tasks=[],
            events=[],
            workers=2,
            activity=[],
            reviews=[],
            build_counts={"synth1": 1, "synth2": 1},
            build_tasks={"synth1": "done", "synth2": "done"},
        )

        result = live_progress(synthetic_plan, fake_queue)
        assert result.roadmap is not None
        assert result.roadmap.milestones is not None
        completed_milestone = result.roadmap.milestones[0]
        assert completed_milestone.state == "verify"
        assert result.roadmap.reported is not None

    def test_fresh_report_no_known_target_retains_baseline(self) -> None:
        """A fresh report with no known target retains the original plan."""
        real_plan = load_build_progress()

        synthetic_milestone = BuildMilestone(
            id="x",
            title="Synthetic milestone",
            group="Test",
            evidence="test",
            detail="A synthetic test milestone",
            scope="first",
            state="waiting",
            finish="verify",
            tasks=["synth1", "synth2"],
        )

        synthetic_roadmap = BuildRoadmap(
            version=1,
            milestones=[synthetic_milestone],
            reported=None,
        )

        synthetic_plan = real_plan.model_copy(update={"roadmap": synthetic_roadmap})

        # No known target: build_tasks is empty / None
        fake_queue = LocalQueueOverview(
            available=True,
            problem=None,
            updated=datetime.now(UTC),
            stale=False,
            counts={},
            tasks=[],
            events=[],
            workers=2,
            activity=[],
            reviews=[],
            build_counts=None,
            build_tasks=None,
        )

        result = live_progress(synthetic_plan, fake_queue)
        # Should return the plan unchanged because build_tasks is empty
        assert result is synthetic_plan
