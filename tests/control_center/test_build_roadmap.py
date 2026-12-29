"""Validate three roadmap scopes and all five acceptance states."""

import pytest
from pydantic import ValidationError

from control_center.contract.build_progress import (
    BuildMilestone,
    BuildProgress,
    BuildRoadmap,
)

VALID_STATES = ["done", "building", "verify", "waiting", "unplanned"]
VALID_SCOPES = ["first", "full", "later"]


def _base_milestone_kwargs(
    *,
    state: str = "done",
    scope: str = "first",
    id_: str = "m-1",
    group: str = "grp",
    title: str = "Title",
    detail: str = "Detail",
    evidence: str = "Evi",
) -> dict:
    """Return a minimal valid keyword dict for a BuildMilestone."""
    return {
        "id": id_,
        "group": group,
        "scope": scope,
        "title": title,
        "state": state,
        "detail": detail,
        "evidence": evidence,
    }


def _base_roadmap_kwargs(milestones: list[dict] | None = None) -> dict:
    """Return a minimal valid keyword dict for a BuildRoadmap."""
    if milestones is None:
        milestones = [_base_milestone_kwargs()]
    return {"version": 1, "milestones": milestones}


def _base_progress_kwargs(
    *,
    roadmap: dict | None = None,
) -> dict:
    """Return a minimal valid keyword dict for a BuildProgress."""
    return {
        "updated": "2025-01-01",
        "focus": {
            "phase": "p1",
            "slice": "p1.s1",
            "title": "Focus",
            "note": "N",
        },
        "next": ["p2"],
        "phases": [
            {
                "id": "p1",
                "name": "Phase 1",
                "about": "About 1",
                "state": "building",
                "slices_done": 1,
                "slices_total": 2,
                "note": "N",
            }
        ],
        "roadmap": roadmap,
    }


class TestBuildMilestoneStates:
    """All five valid acceptance states must be accepted."""

    def test_all_states_accepted(self) -> None:
        """Every valid state builds a milestone without error."""
        for state in VALID_STATES:
            m = BuildMilestone(**_base_milestone_kwargs(state=state))
            assert m.state == state

    def test_invalid_state_rejected(self) -> None:
        """An unknown state raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildMilestone(**_base_milestone_kwargs(state="bogus"))


class TestBuildMilestoneScopes:
    """All three valid scopes must be accepted."""

    def test_all_scopes_accepted(self) -> None:
        """Every valid scope builds a milestone without error."""
        for scope in VALID_SCOPES:
            m = BuildMilestone(**_base_milestone_kwargs(scope=scope))
            assert m.scope == scope

    def test_invalid_scope_rejected(self) -> None:
        """An unknown scope raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildMilestone(**_base_milestone_kwargs(scope="bogus"))


class TestBuildMilestoneMissingEmpty:
    """Missing or empty required fields must raise ValidationError."""

    def test_missing_id_rejected(self) -> None:
        """Omitting id raises ValidationError."""
        data = _base_milestone_kwargs()
        del data["id"]
        with pytest.raises(ValidationError):
            BuildMilestone(**data)

    def test_empty_id_rejected(self) -> None:
        """Empty string id raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildMilestone(**_base_milestone_kwargs(id_=""))

    def test_missing_group_rejected(self) -> None:
        """Omitting group raises ValidationError."""
        data = _base_milestone_kwargs()
        del data["group"]
        with pytest.raises(ValidationError):
            BuildMilestone(**data)

    def test_empty_group_rejected(self) -> None:
        """Empty string group raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildMilestone(**_base_milestone_kwargs(group=""))

    def test_missing_title_rejected(self) -> None:
        """Omitting title raises ValidationError."""
        data = _base_milestone_kwargs()
        del data["title"]
        with pytest.raises(ValidationError):
            BuildMilestone(**data)

    def test_empty_title_rejected(self) -> None:
        """Empty string title raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildMilestone(**_base_milestone_kwargs(title=""))

    def test_missing_detail_rejected(self) -> None:
        """Omitting detail raises ValidationError."""
        data = _base_milestone_kwargs()
        del data["detail"]
        with pytest.raises(ValidationError):
            BuildMilestone(**data)

    def test_empty_detail_rejected(self) -> None:
        """Empty string detail raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildMilestone(**_base_milestone_kwargs(detail=""))

    def test_missing_evidence_rejected(self) -> None:
        """Omitting evidence raises ValidationError."""
        data = _base_milestone_kwargs()
        del data["evidence"]
        with pytest.raises(ValidationError):
            BuildMilestone(**data)

    def test_empty_evidence_rejected(self) -> None:
        """Empty string evidence raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildMilestone(**_base_milestone_kwargs(evidence=""))


class TestBuildRoadmapVersion:
    """Version must be exactly 1; version 2 or missing is rejected."""

    def test_valid_version_accepted(self) -> None:
        """Version 1 is accepted."""
        rm = BuildRoadmap(**_base_roadmap_kwargs())
        assert rm.version == 1

    def test_invalid_version_two_rejected(self) -> None:
        """Version 2 raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildRoadmap(version=2, milestones=[])

    def test_missing_version_rejected(self) -> None:
        """Omitting version raises ValidationError."""
        data = _base_roadmap_kwargs()
        del data["version"]
        with pytest.raises(ValidationError):
            BuildRoadmap(**data)


class TestBuildRoadmapEmptyList:
    """An empty milestones list must raise ValidationError."""

    def test_empty_milestones_rejected(self) -> None:
        """Empty milestones list raises ValidationError."""
        with pytest.raises(ValidationError):
            BuildRoadmap(version=1, milestones=[])


class TestBuildProgressOldShape:
    """An old shape with updated, focus, next and phases but no roadmap
    should parse fine and yield roadmap None.
    """

    def test_old_shape_parses_with_none_roadmap(self) -> None:
        """Old shape without roadmap field parses to roadmap None."""
        data = _base_progress_kwargs(roadmap=None)
        progress = BuildProgress(**data)
        assert progress.roadmap is None
        assert progress.updated == "2025-01-01"
        assert progress.focus.phase == "p1"
        assert progress.next == ["p2"]
        assert len(progress.phases) == 1


class TestRoadmapRoundTrip:
    """A nested roadmap with at least two entries round trips in order."""

    def test_roundtrip_two_entries_in_order(self) -> None:
        """Two-milestone roadmap serialises and deserialises in order."""
        milestones = [
            _base_milestone_kwargs(id_="m-1", title="First", detail="d1"),
            _base_milestone_kwargs(id_="m-2", title="Second", detail="d2"),
        ]
        roadmap_data = _base_roadmap_kwargs(milestones=milestones)
        roadmap = BuildRoadmap(**roadmap_data)

        # Round trip through JSON
        json_str = roadmap.model_dump_json()
        parsed = BuildRoadmap.model_validate_json(json_str)

        assert len(parsed.milestones) == 2
        assert parsed.milestones[0].id == "m-1"
        assert parsed.milestones[0].title == "First"
        assert parsed.milestones[1].id == "m-2"
        assert parsed.milestones[1].title == "Second"


class TestRoadmapPropertyReference:
    """Use an independent reference to assert properties on milestones."""

    @pytest.mark.parametrize(
        "state",
        VALID_STATES,
    )
    @pytest.mark.parametrize(
        "scope",
        VALID_SCOPES,
    )
    def test_milestone_property_independence(self, state: str, scope: str) -> None:
        """Each milestone state and scope pair is independently valid."""
        m = BuildMilestone(**_base_milestone_kwargs(state=state, scope=scope))
        assert m.state == state
        assert m.scope == scope

    def test_milestone_ids_are_stored(self) -> None:
        """Milestone ids are stored exactly as given."""
        for i in range(5):
            m = BuildMilestone(**_base_milestone_kwargs(id_=f"mid-{i}"))
            assert m.id == f"mid-{i}"

    def test_milestone_groups_are_stored(self) -> None:
        """Milestone groups are stored exactly as given."""
        for i in range(5):
            m = BuildMilestone(**_base_milestone_kwargs(group=f"group-{i}"))
            assert m.group == f"group-{i}"

    def test_milestone_titles_are_stored(self) -> None:
        """Milestone titles are stored exactly as given."""
        for i in range(5):
            m = BuildMilestone(**_base_milestone_kwargs(title=f"Title-{i}"))
            assert m.title == f"Title-{i}"

    def test_milestone_details_are_stored(self) -> None:
        """Milestone details are stored exactly as given."""
        for i in range(5):
            m = BuildMilestone(**_base_milestone_kwargs(detail=f"Detail-{i}"))
            assert m.detail == f"Detail-{i}"

    def test_milestone_evidence_is_stored(self) -> None:
        """Milestone evidence is stored exactly as given."""
        for i in range(5):
            m = BuildMilestone(**_base_milestone_kwargs(evidence=f"Evi-{i}"))
            assert m.evidence == f"Evi-{i}"


class TestProgressWithRoadmap:
    """BuildProgress with a roadmap containing milestones."""

    def test_progress_with_roadmap_parsed(self) -> None:
        """Progress with a roadmap parses and preserves milestones."""
        milestones = [
            _base_milestone_kwargs(id_="m-1", state="done"),
            _base_milestone_kwargs(id_="m-2", state="building"),
        ]
        roadmap_data = _base_roadmap_kwargs(milestones=milestones)
        progress = BuildProgress(**_base_progress_kwargs(roadmap=roadmap_data))
        assert progress.roadmap is not None
        assert len(progress.roadmap.milestones) == 2
        assert progress.roadmap.milestones[0].state == "done"
        assert progress.roadmap.milestones[1].state == "building"

    def test_progress_roundtrip_with_roadmap(self) -> None:
        """Full progress with roadmap round trips through JSON."""
        milestones = [
            _base_milestone_kwargs(id_="m-1", state="done"),
            _base_milestone_kwargs(id_="m-2", state="verify"),
        ]
        roadmap_data = _base_roadmap_kwargs(milestones=milestones)
        progress = BuildProgress(**_base_progress_kwargs(roadmap=roadmap_data))

        json_str = progress.model_dump_json()
        parsed = BuildProgress.model_validate_json(json_str)

        assert parsed.roadmap is not None
        assert len(parsed.roadmap.milestones) == 2
        assert parsed.roadmap.milestones[0].id == "m-1"
        assert parsed.roadmap.milestones[1].id == "m-2"


class TestMilestoneScopesInRoadmap:
    """All three scopes are valid within a roadmap."""

    @pytest.mark.parametrize("scope", VALID_SCOPES)
    def test_scope_in_roadmap(self, scope: str) -> None:
        """Each scope is accepted in a roadmap milestone."""
        milestones = [_base_milestone_kwargs(scope=scope)]
        rm = BuildRoadmap(version=1, milestones=milestones)
        assert rm.milestones[0].scope == scope


class TestMilestoneStatesInRoadmap:
    """All five states are valid within a roadmap."""

    @pytest.mark.parametrize("state", VALID_STATES)
    def test_state_in_roadmap(self, state: str) -> None:
        """Each state is accepted in a roadmap milestone."""
        milestones = [_base_milestone_kwargs(state=state)]
        rm = BuildRoadmap(version=1, milestones=milestones)
        assert rm.milestones[0].state == state
