"""Property tests for valid_slug, may_push, create_repo and push in forge.py."""

from __future__ import annotations

import re

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from aiplatform.development.forge import (
    UNPUSHED_PREFIXES,
    ForgeError,
    MockForge,
    may_push,
    valid_slug,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{2,31}$")


def _independent_valid_slug(slug: str, retired: frozenset[str]) -> bool:
    """Independent check: regex, no `--`, no trailing `-`, not retired."""
    if slug in retired or "--" in slug or slug.endswith("-"):
        return False
    return _SLUG_RE.fullmatch(slug) is not None


# Valid slug: starts with a letter, 3-32 chars, lowercase letters/digits/hyphens,
# no `--`, no trailing `-`.
_valid_slug_strat = st.builds(
    lambda first, rest: first + rest,
    first=st.text(min_size=1, max_size=1, alphabet="a-z"),
    rest=st.text(min_size=2, max_size=31, alphabet="a-z0-9-"),
).filter(
    lambda s: not s.startswith("-") and "--" not in s and not s.endswith("-"),
)

_invalid_slug_strat = st.one_of(
    st.text(min_size=1, alphabet="0-9"),  # starts with digit
    st.text(min_size=1, alphabet="A-Z"),  # uppercase
    st.just("--"),
    st.just("ab"),  # too short
    st.text(min_size=33, alphabet="a-z"),  # too long
    st.just("a--b"),
    st.just("abc-"),
    st.just("-abc"),
    st.just(""),
)

_retired_slug_strat = _valid_slug_strat.map(frozenset)

_data_class_strat = st.one_of(
    st.just("public"),
    st.just("internal"),
    st.just("restricted"),
    st.just("confidential"),
    st.just("unknown"),
    st.just(""),
    st.text(min_size=1, alphabet="a-z"),
)

_ref_strat = st.one_of(
    st.just("refs/heads/main"),
    st.just("refs/heads/develop"),
    st.just("refs/heads/feature-x"),
    st.just("refs/snapshots/daily"),
    st.just("spike/test"),
    st.just("work/.scratch/thing"),
    st.just("refs/heads/spike/thing"),
    st.just("refs/heads/work/.scratch/thing"),
    st.just("refs/heads/refs/snapshots/x"),
    st.just("refs/tags/v1.0"),
    st.just("refs/heads/refs/snapshots/x"),
)

_commit_strat = st.text(min_size=1, alphabet="0123456789abcdef")
_invalid_commit_strat = st.one_of(
    st.text(min_size=1, alphabet="0123456789ABCDEF"),  # uppercase
    st.text(min_size=1, alphabet="0123456789abcdefg"),  # too many chars
    st.just("g" * 40),
    st.just("a" * 39),
    st.just("a" * 41),
    st.just("not-a-commit"),
    st.just(""),
)

# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@given(slug=_valid_slug_strat, retired=_retired_slug_strat)
@settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.filter_too_much],
)
def test_valid_slug_agrees_with_independent_check(slug: str, retired: frozenset[str]) -> None:
    """valid_slug agrees with an independent regex-based check on generated slugs."""
    assert valid_slug(slug, retired) == _independent_valid_slug(slug, retired)


@given(slug=_valid_slug_strat, retired=_retired_slug_strat)
@settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.filter_too_much],
)
def test_retired_slug_is_never_valid(slug: str, retired: frozenset[str]) -> None:
    """A retired slug is never considered valid."""
    retired_with_slug = retired | frozenset({slug})
    assert valid_slug(slug, retired_with_slug) is False


@given(data_class=_data_class_strat, ref=_ref_strat)
@settings(max_examples=200, deadline=None)
def test_may_push_rejects_non_public_internal(data_class: str, ref: str) -> None:
    """may_push is False for every data class other than public and internal."""
    if data_class not in {"public", "internal"}:
        assert may_push(data_class, ref) is False


@given(data_class=st.just("public"), ref=_ref_strat)
@settings(max_examples=200, deadline=None)
def test_may_push_rejects_unpushed_refs_public(data_class: str, ref: str) -> None:
    """may_push is False for refs under each UNPUSHED_PREFIXES entry (public)."""
    branch = ref.removeprefix("refs/heads/")
    if any(branch.startswith(p) or ref.startswith(p) for p in UNPUSHED_PREFIXES):
        assert may_push(data_class, ref) is False


@given(data_class=st.just("internal"), ref=_ref_strat)
@settings(max_examples=200, deadline=None)
def test_may_push_rejects_unpushed_refs_internal(data_class: str, ref: str) -> None:
    """may_push is False for refs under each UNPUSHED_PREFIXES entry (internal)."""
    branch = ref.removeprefix("refs/heads/")
    if any(branch.startswith(p) or ref.startswith(p) for p in UNPUSHED_PREFIXES):
        assert may_push(data_class, ref) is False


@given(slug=_invalid_slug_strat)
@settings(max_examples=200, deadline=None)
def test_create_repo_refuses_invalid_slug(slug: str) -> None:
    """create_repo refuses an invalid slug."""
    forge = MockForge()
    with pytest.raises(ForgeError, match="Invalid slug"):
        forge.create_repo(slug)


@given(slug=_valid_slug_strat)
@settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.filter_too_much],
)
def test_create_repo_refuses_public_repo(slug: str) -> None:
    """create_repo refuses public repos (private=False)."""
    forge = MockForge()
    with pytest.raises(ForgeError, match="must be private"):
        forge.create_repo(slug, private=False)


@given(slug=_valid_slug_strat)
@settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.filter_too_much],
)
def test_create_repo_refuses_duplicate_slug(slug: str) -> None:
    """create_repo refuses duplicate slugs."""
    forge = MockForge()
    forge.create_repo(slug)
    with pytest.raises(ForgeError, match="already exists"):
        forge.create_repo(slug)


@given(slug=_valid_slug_strat, commit=_invalid_commit_strat)
@settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.filter_too_much],
)
def test_push_refuses_invalid_commit(slug: str, commit: str) -> None:
    """Push refuses a commit that is not exactly 40 lower-case hex digits."""
    forge = MockForge()
    forge.create_repo(slug)
    with pytest.raises(ForgeError, match="Invalid commit"):
        forge.push(slug, "main", commit)


@given(slug=_valid_slug_strat)
@settings(
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.filter_too_much],
)
def test_push_refuses_archived_repo(slug: str) -> None:
    """Push refuses an archived repository."""
    forge = MockForge()
    repo = forge.create_repo(slug)
    repo.archived = True
    with pytest.raises(ForgeError, match="archived"):
        forge.push(slug, "main", "a" * 40)
