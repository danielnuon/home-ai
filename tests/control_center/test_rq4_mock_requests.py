"""The made-up factory requests follow the rules of the real ones (rq4)."""

import hashlib

import pytest

from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.mock.requests import MOCK_REQUIREMENTS, MockRequests

DIGEST = hashlib.sha256(MOCK_REQUIREMENTS.encode()).hexdigest()
FINISHED = "This request is already finished."
NOT_WAITING = "This request isn't waiting for your approval."


def test_the_list() -> None:
    """Three requests, the latest change first, without their requirements."""
    listed = MockRequests().overview()
    assert (listed.available, listed.problem) == (True, "")
    assert [
        (r.id, r.title, r.state, r.note, str(r.updated), hasattr(r, "requirements"))
        for r in listed.requests
    ] == [
        (
            "idea-mock-a",
            "Reading list",
            "wait_owner",
            "read the requirements",
            "2026-01-02 12:00:00+00:00",
            False,
        ),
        (
            "idea-mock-b",
            "Reading list",
            "building",
            "2 of 3 tasks done",
            "2026-01-02 11:00:00+00:00",
            False,
        ),
        ("idea-mock-c", "Reading list", "merged", "", "2026-01-02 10:00:00+00:00", False),
    ]


@pytest.mark.parametrize("request_id", ["idea-mock-a", "idea-mock-b", "idea-mock-c"])
def test_one_request(request_id: str) -> None:
    """Each holds the requirements and their digest."""
    view = MockRequests().get(request_id)
    assert (view.id, view.requirements, view.digest) == (request_id, MOCK_REQUIREMENTS, DIGEST)


def test_an_unknown_request() -> None:
    """Every action refuses an id it doesn't hold, in the same words."""
    backend = MockRequests()
    for action in (backend.get, backend.cancel, lambda name: backend.approve(name, DIGEST)):
        with pytest.raises(NotFoundError) as caught:
            action("idea-mock-d")
        assert caught.value.reason == "No such request."


def test_approve() -> None:
    """An approval moves the request on once and keeps the rest of it."""
    backend = MockRequests()
    before = backend.get("idea-mock-a")
    backend.approve("idea-mock-a", DIGEST)
    after = backend.get("idea-mock-a")
    assert (after.state, after.note) == ("planning", "splitting the work")
    assert (after.updated, after.digest) == (before.updated, before.digest)
    with pytest.raises(ConflictError) as caught:
        backend.approve("idea-mock-a", DIGEST)
    assert caught.value.reason == NOT_WAITING


@pytest.mark.parametrize(
    ("request_id", "digest", "reason"),
    [
        ("idea-mock-a", "0" * 64, "The requirements changed. Read them again."),
        ("idea-mock-b", DIGEST, NOT_WAITING),
        ("idea-mock-c", DIGEST, NOT_WAITING),
    ],
)
def test_a_refused_approval_changes_nothing(request_id: str, digest: str, reason: str) -> None:
    """The wrong text or the wrong state is refused."""
    backend = MockRequests()
    with pytest.raises(ConflictError) as caught:
        backend.approve(request_id, digest)
    assert caught.value.reason == reason
    assert backend.overview() == MockRequests().overview()


@pytest.mark.parametrize("request_id", ["idea-mock-a", "idea-mock-b"])
def test_cancel(request_id: str) -> None:
    """An open request can be cancelled, once."""
    backend = MockRequests()
    backend.cancel(request_id)
    view = backend.get(request_id)
    assert (view.state, view.note) == ("cancelled", "")
    with pytest.raises(ConflictError) as caught:
        backend.cancel(request_id)
    assert caught.value.reason == FINISHED


def test_a_merged_request_cannot_be_cancelled() -> None:
    """What is on main stays there."""
    with pytest.raises(ConflictError) as caught:
        MockRequests().cancel("idea-mock-c")
    assert caught.value.reason == FINISHED


def test_each_one_starts_fresh() -> None:
    """Two backends don't share state."""
    first, second = MockRequests(), MockRequests()
    first.cancel("idea-mock-a")
    assert second.get("idea-mock-a").state == "wait_owner"
