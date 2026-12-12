"""Property tests for the review request store (phase 11 hardening)."""

import sqlite3

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from aiplatform.development.review_requests import ReviewError, ReviewRequests
from aiplatform.task_store.store import migrate

A, B = "a" * 40, "b" * 40


@pytest.fixture
def rr() -> ReviewRequests:
    """Review requests over an in-memory, migrated tasks.db."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    migrate(conn)
    return ReviewRequests(conn)


# ---------------------------------------------------------------------------
# Strategy helpers
# ---------------------------------------------------------------------------

_hex40 = st.text(min_size=40, max_size=40, alphabet="0123456789abcdef")
_repo = st.text(
    min_size=1,
    max_size=20,
    alphabet=st.characters(blacklist_characters="/\\\x00", blacklist_categories=["Cs"]),
)
_work_item = st.text(
    min_size=1,
    max_size=30,
    alphabet=st.characters(blacklist_characters="/\\\x00", blacklist_categories=["Cs"]),
)
_diff = st.binary(min_size=1, max_size=256)
_review_path = st.text(
    min_size=1,
    max_size=100,
    alphabet=st.characters(
        blacklist_characters="\x00", whitelist_categories=["Ll", "Lu", "Nd", "Pc", "Pd", "Po", "Zs"]
    ),
).filter(lambda s: s.strip())


def _distinct_base_head() -> st.SearchStrategy[tuple[str, str]]:
    """Generate two distinct 40-char hex strings."""
    return _hex40.flatmap(
        lambda base: _hex40.map(lambda head: (base, head)).filter(lambda pair: pair[0] != pair[1])
    )


_repo_base_head_diff = st.tuples(_repo, _distinct_base_head(), _diff).map(
    lambda t: (t[0], t[1][0], t[1][1], t[2])
)


# ---------------------------------------------------------------------------
# 1. IDs are unique over many creates
# ---------------------------------------------------------------------------


@given(_repo_base_head_diff)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_ids_are_unique_over_many_creates(
    rr: ReviewRequests,
    repo_base_head_diff: tuple[str, str, str, bytes],
) -> None:
    """Every create returns a distinct id even with repeated inputs."""
    repo, base, head, diff = repo_base_head_diff
    ids: list[str] = []
    for _ in range(10):
        rid = rr.create(repo, base, head, diff, work_item_id="WI-1")
        ids.append(rid)
    assert len(set(ids)) == len(ids)


# ---------------------------------------------------------------------------
# 2. New request for same work item supersedes the old open one
# ---------------------------------------------------------------------------


@given(_repo_base_head_diff)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_new_request_supersedes_old_open(
    rr: ReviewRequests,
    repo_base_head_diff: tuple[str, str, str, bytes],
) -> None:
    """A new request for the same work item supersedes the previous open one."""
    repo, base, head, diff = repo_base_head_diff
    old_id = rr.create(repo, base, head, diff, work_item_id="WI-1")
    new_id = rr.create(repo, base, head, diff, work_item_id="WI-1")
    assert old_id != new_id
    assert rr.get(old_id).status == "superseded"
    assert rr.get(new_id).status == "open"


# ---------------------------------------------------------------------------
# 3. get of an unknown id raises KeyError
# ---------------------------------------------------------------------------


@given(st.text(min_size=1, max_size=20))
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_get_unknown_id_raises(rr: ReviewRequests, fake_id: str) -> None:
    """Fetching a request id that was never created raises KeyError."""
    with pytest.raises(KeyError):
        rr.get(fake_id)


# ---------------------------------------------------------------------------
# 4. Illegal status moves raise and leave the row unchanged
# ---------------------------------------------------------------------------


@given(_repo_base_head_diff)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_illegal_status_move_raises_and_unchanged(
    rr: ReviewRequests,
    repo_base_head_diff: tuple[str, str, str, bytes],
) -> None:
    """An illegal status transition raises ReviewError and leaves status unchanged."""
    repo, base, head, diff = repo_base_head_diff
    rid = rr.create(repo, base, head, diff, work_item_id="WI-1")
    initial = rr.get(rid).status
    with pytest.raises(ReviewError):
        rr.set_status(rid, "open")
    assert rr.get(rid).status == initial


# ---------------------------------------------------------------------------
# 5. review_path is kept when a later call passes None
# ---------------------------------------------------------------------------


@given(_repo_base_head_diff, _review_path)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_review_path_kept_on_later_none(
    rr: ReviewRequests,
    repo_base_head_diff: tuple[str, str, str, bytes],
    path: str,
) -> None:
    """Setting review_path then moving to merged with None keeps the path."""
    repo, base, head, diff = repo_base_head_diff
    rid = rr.create(repo, base, head, diff, work_item_id="WI-1")
    rr.set_status(rid, "approved", review_path=path)
    rr.set_status(rid, "merged", review_path=None)
    assert rr.get(rid).review_path == path


# ---------------------------------------------------------------------------
# 6. Malformed commits are refused
# ---------------------------------------------------------------------------


@given(_repo, _diff)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_malformed_commit_39_hex_refused(rr: ReviewRequests, repo: str, diff: bytes) -> None:
    """A commit id with 39 hex chars is refused."""
    short = "a" * 39
    with pytest.raises(ReviewError):
        rr.create(repo, short, B, diff, work_item_id="WI-1")


@given(_repo, _diff)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_malformed_commit_41_hex_refused(rr: ReviewRequests, repo: str, diff: bytes) -> None:
    """A commit id with 41 hex chars is refused."""
    long_ = "a" * 41
    with pytest.raises(ReviewError):
        rr.create(repo, long_, B, diff, work_item_id="WI-1")


@given(_repo, _diff)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_malformed_commit_upper_case_refused(rr: ReviewRequests, repo: str, diff: bytes) -> None:
    """A commit id with upper-case hex chars is refused."""
    upper = "A" * 40
    with pytest.raises(ReviewError):
        rr.create(repo, upper, B, diff, work_item_id="WI-1")


@given(_repo, _diff)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_malformed_commit_trailing_newline_refused(
    rr: ReviewRequests, repo: str, diff: bytes
) -> None:
    """A commit id with a trailing newline is refused."""
    with_newline = A + "\n"
    with pytest.raises(ReviewError):
        rr.create(repo, with_newline, B, diff, work_item_id="WI-1")


# ---------------------------------------------------------------------------
# 7. Hypothesis-generated repo names round-trip through create/get
# ---------------------------------------------------------------------------


@given(_repo_base_head_diff)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_repo_round_trips(
    rr: ReviewRequests,
    repo_base_head_diff: tuple[str, str, str, bytes],
) -> None:
    """A Hypothesis-generated repo name is preserved through create and get."""
    repo, base, head, diff = repo_base_head_diff
    rid = rr.create(repo, base, head, diff, work_item_id="WI-1")
    assert rr.get(rid).repo == repo


# ---------------------------------------------------------------------------
# 8. work_item_id round-trips through create/get
# ---------------------------------------------------------------------------


@given(_repo_base_head_diff, _work_item)
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_work_item_id_round_trips(
    rr: ReviewRequests,
    repo_base_head_diff: tuple[str, str, str, bytes],
    wi: str,
) -> None:
    """A Hypothesis-generated work_item_id is preserved through create and get."""
    repo, base, head, diff = repo_base_head_diff
    rid = rr.create(repo, base, head, diff, work_item_id=wi)
    assert rr.get(rid).work_item_id == wi
