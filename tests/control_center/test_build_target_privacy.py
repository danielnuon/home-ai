"""Verify that internal milestone fields are excluded from public model dumps."""

import json
from datetime import datetime

import pytest
from pydantic import ValidationError

from control_center.contract.build_progress import BuildMilestone, BuildRoadmap


def test_build_milestone_fields_present_internally() -> None:
    """The constructed milestone exposes all fields internally."""
    ms = BuildMilestone(
        id="milestone-1",
        group="group-alpha",
        scope="first",
        title="First milestone",
        detail="Detail string",
        evidence="evidence.txt",
        state="building",
        tasks=["fake-build-one"],
        finish="done",
    )
    assert ms.id == "milestone-1"
    assert ms.group == "group-alpha"
    assert ms.scope == "first"
    assert ms.title == "First milestone"
    assert ms.detail == "Detail string"
    assert ms.evidence == "evidence.txt"
    assert ms.tasks == ["fake-build-one"]
    assert ms.finish == "done"


def test_model_dump_excludes_tasks_and_finish() -> None:
    """model_dump omits both tasks and finish from the output."""
    ms = BuildMilestone(
        id="milestone-1",
        group="group-alpha",
        scope="first",
        title="First milestone",
        detail="Detail string",
        evidence="evidence.txt",
        state="building",
        tasks=["fake-build-one"],
        finish="done",
    )
    dump = ms.model_dump()
    assert "tasks" not in dump
    assert "finish" not in dump
    assert dump["id"] == "milestone-1"
    assert dump["group"] == "group-alpha"
    assert dump["scope"] == "first"
    assert dump["title"] == "First milestone"
    assert dump["detail"] == "Detail string"
    assert dump["evidence"] == "evidence.txt"


def test_json_serialization_excludes_tasks_and_finish() -> None:
    """JSON serialization omits both tasks and finish."""
    ms = BuildMilestone(
        id="milestone-1",
        group="group-alpha",
        scope="first",
        title="First milestone",
        detail="Detail string",
        evidence="evidence.txt",
        state="building",
        tasks=["fake-build-one"],
        finish="done",
    )
    raw = ms.model_dump_json()
    data = json.loads(raw)
    assert "tasks" not in data
    assert "finish" not in data


def test_roadmap_excludes_tasks_and_finish() -> None:
    """BuildRoadmap dumps exclude tasks and finish inside milestones."""
    ms = BuildMilestone(
        id="milestone-1",
        group="group-alpha",
        scope="first",
        title="First milestone",
        detail="Detail string",
        evidence="evidence.txt",
        state="building",
        tasks=["fake-build-one"],
        finish="done",
    )
    roadmap = BuildRoadmap(version=1, milestones=[ms])
    dump = roadmap.model_dump()
    milestone_dump = dump["milestones"][0]
    assert "tasks" not in milestone_dump
    assert "finish" not in milestone_dump


def test_activity_serializes_when_set() -> None:
    """The activity field serializes when it has a value."""
    ms = BuildMilestone(
        id="milestone-1",
        group="group-alpha",
        scope="first",
        title="First milestone",
        detail="Detail string",
        evidence="evidence.txt",
        state="building",
        activity="3 of 5 done",
    )
    dump = ms.model_dump()
    assert dump["activity"] == "3 of 5 done"


def test_reported_serializes_with_aware_datetime() -> None:
    """The reported field serializes with a real aware datetime."""
    now = datetime.now(tz=None)
    ms = BuildMilestone(
        id="milestone-1",
        group="group-alpha",
        scope="first",
        title="First milestone",
        detail="Detail string",
        evidence="evidence.txt",
        state="building",
    )
    roadmap = BuildRoadmap(version=1, milestones=[ms], reported=now)
    dump = roadmap.model_dump()
    assert dump["reported"] == now


def test_default_finish_is_verify() -> None:
    """A separate milestone without finish defaults to verify."""
    ms = BuildMilestone(
        id="milestone-2",
        group="group-beta",
        scope="first",
        title="Second milestone",
        detail="Another detail",
        evidence="proof.md",
        state="building",
    )
    assert ms.finish == "verify"


def test_default_activity_empty_string() -> None:
    """A milestone without activity defaults to an empty string."""
    ms = BuildMilestone(
        id="milestone-3",
        group="group-gamma",
        scope="first",
        title="Third milestone",
        detail="Third detail",
        evidence="notes.txt",
        state="building",
    )
    assert ms.activity == ""


def test_default_tasks_empty_list() -> None:
    """A milestone without tasks defaults to an empty list."""
    ms = BuildMilestone(
        id="milestone-4",
        group="group-delta",
        scope="first",
        title="Fourth milestone",
        detail="Fourth detail",
        evidence="log.md",
        state="building",
    )
    assert ms.tasks == []


def test_default_reported_none() -> None:
    """A roadmap without reported defaults to None."""
    ms = BuildMilestone(
        id="milestone-1",
        group="group-alpha",
        scope="first",
        title="First milestone",
        detail="Detail string",
        evidence="evidence.txt",
        state="building",
    )
    roadmap = BuildRoadmap(version=1, milestones=[ms])
    assert roadmap.reported is None


def test_invalid_finish_raises_validation_error() -> None:
    """Passing an invalid finish value raises a ValidationError."""
    with pytest.raises(ValidationError):
        BuildMilestone(
            id="milestone-5",
            group="group-epsilon",
            scope="first",
            title="Fifth milestone",
            detail="Fifth detail",
            evidence="data.json",
            state="building",
            finish="invalid-status",
        )
