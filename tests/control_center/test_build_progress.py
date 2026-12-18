"""The build progress file and GET /build-progress (decision 249)."""

from collections import Counter

from fastapi.testclient import TestClient

from control_center.routes.build_progress import load_build_progress

SPEC_PHASES = ["v1", "0", "1", "2", "3"]
"""The kept v1 base, then the pivot plan's phases 0 to 3 (decision 251)."""


def test_file_matches_the_contract_and_lists_every_spec_phase_once() -> None:
    """The file validates and has the v1 base and each pivot phase once, in order."""
    progress = load_build_progress()
    ids = [phase.id for phase in progress.phases]
    assert ids == SPEC_PHASES
    assert Counter(ids).most_common(1)[0][1] == 1
    assert all(phase.about.strip() for phase in progress.phases)


def test_slice_counts_are_consistent() -> None:
    """Slice counts come in pairs, stay in range, and a done phase has all its slices."""
    for phase in load_build_progress().phases:
        assert (phase.slices_done is None) == (phase.slices_total is None), phase.id
        if phase.slices_total is not None:
            assert phase.slices_done is not None
            assert 0 <= phase.slices_done <= phase.slices_total, phase.id
        if phase.state == "done":
            assert phase.slices_done == phase.slices_total, phase.id


def test_focus_names_a_phase_that_is_being_built() -> None:
    """The focus is a phase being built, with one of its own slices, and something is next."""
    progress = load_build_progress()
    states = {phase.id: phase.state for phase in progress.phases}
    assert states[progress.focus.phase] == "building"
    assert progress.focus.slice.startswith(f"{progress.focus.phase}.")
    assert progress.next


def test_endpoint_serves_the_file(client: TestClient) -> None:
    """GET /build-progress answers with the shipped file."""
    response = client.get("/api/v1/build-progress")
    assert response.status_code == 200
    assert response.json()["focus"]["phase"] == load_build_progress().focus.phase
