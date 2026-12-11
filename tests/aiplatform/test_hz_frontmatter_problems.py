"""Property and fuzz tests for frontmatter_problems (spec 19.6, 19.7, 22.9; decision 235)."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.development.docs_checks import frontmatter_problems

GOOD = {
    "id": "ADR-0007",
    "title": "T",
    "type": "adr",
    "status": "accepted",
    "owner_role": "ARC-1",
    "approver": "owner",
    "created": "2026-10-24",
    "last_reviewed": "2026-10-24",
    "review_cadence_days": "180",
    "data_class": "internal",
    "covers": ["src/**"],
    "supersedes": [],
}


class TestGoodFrontmatter:
    """Valid frontmatter produces no problems."""

    def test_good_frontmatter_is_clean(self) -> None:
        """GOOD frontmatter yields an empty problem list."""
        assert frontmatter_problems(GOOD, path="doc.md") == []


class TestFuzzFrontmatter:
    """Fuzz tests for frontmatter_problems robustness."""

    def test_no_crash_on_arbitrary_short_text_values(self) -> None:
        """Arbitrary short text values never raise."""
        meta = {
            "id": "x",
            "title": "y",
            "type": "z",
            "status": "w",
            "owner_role": "a",
            "approver": "b",
            "created": "c",
            "last_reviewed": "d",
            "review_cadence_days": "e",
            "data_class": "f",
        }
        result = frontmatter_problems(meta, path="fuzz.md")
        assert isinstance(result, list)

    @pytest.mark.xfail(strict=True, reason="BUG: TypeError unhashable type list in _check_type")
    def test_no_crash_with_list_values_in_non_list_keys(self) -> None:
        """List values in non-list keys do not raise."""
        meta = {
            "id": ["a"],
            "title": ["b"],
            "type": ["c"],
            "status": ["d"],
            "owner_role": ["e"],
            "approver": ["f"],
            "created": ["g"],
            "last_reviewed": ["h"],
            "review_cadence_days": ["i"],
            "data_class": ["j"],
        }
        result = frontmatter_problems(meta, path="fuzz.md")
        assert isinstance(result, list)

    def test_no_crash_with_scalar_in_list_keys(self) -> None:
        """Scalar values in list keys do not raise."""
        meta = {
            "id": "x",
            "title": "y",
            "type": "z",
            "status": "w",
            "owner_role": "a",
            "approver": "b",
            "created": "c",
            "last_reviewed": "d",
            "review_cadence_days": "e",
            "data_class": "f",
            "covers": "not-a-list",
            "supersedes": "also-not-a-list",
        }
        result = frontmatter_problems(meta, path="fuzz.md")
        assert isinstance(result, list)

    def test_result_messages_start_with_path(self) -> None:
        """Every problem message starts with '<path>: '."""
        meta = {
            "id": "x",
            "title": "y",
            "type": "z",
            "status": "w",
            "owner_role": "a",
            "approver": "b",
            "created": "c",
            "last_reviewed": "d",
            "review_cadence_days": "e",
            "data_class": "f",
        }
        result = frontmatter_problems(meta, path="my/path.md")
        for msg in result:
            assert msg.startswith("my/path.md: ")

    def test_idempotent_results(self) -> None:
        """Calling frontmatter_problems twice gives the same result."""
        meta = {
            "id": "x",
            "title": "y",
            "type": "bogus",
            "status": "bogus",
            "owner_role": "a",
            "approver": "b",
            "created": "2026-13-40",
            "last_reviewed": "26-1-1",
            "review_cadence_days": "0",
            "data_class": "unknown",
            "covers": "not-a-list",
            "supersedes": "also-not-a-list",
        }
        result1 = frontmatter_problems(meta, path="doc.md")
        result2 = frontmatter_problems(meta, path="doc.md")
        assert result1 == result2

    def test_missing_required_key_reports_it(self) -> None:
        """Dropping each required key gives at least one problem naming it."""
        for key in (
            "id",
            "title",
            "type",
            "status",
            "owner_role",
            "approver",
            "created",
            "last_reviewed",
            "review_cadence_days",
            "data_class",
        ):
            meta = {k: v for k, v in GOOD.items() if k != key}
            result = frontmatter_problems(meta, path="doc.md")
            assert any(f"doc.md: missing {key}" in msg for msg in result)

    def test_bad_type_is_reported(self) -> None:
        """An out-of-vocabulary type is reported."""
        meta = {**GOOD, "type": "bogus-type"}
        result = frontmatter_problems(meta, path="doc.md")
        assert any("type not in DOC_TYPES" in msg for msg in result)

    def test_bad_status_is_reported(self) -> None:
        """An out-of-vocabulary status is reported."""
        meta = {**GOOD, "status": "bogus-status"}
        result = frontmatter_problems(meta, path="doc.md")
        assert any("status not in DOC_STATUSES" in msg for msg in result)

    @pytest.mark.xfail(strict=True, reason="BUG: regex accepts invalid dates like 2026-13-40")
    def test_bad_dates_are_reported(self) -> None:
        """Bad dates like 2026-13-40 and 26-1-1 are reported."""
        meta = {
            **GOOD,
            "created": "2026-13-40",
            "last_reviewed": "26-1-1",
        }
        result = frontmatter_problems(meta, path="doc.md")
        assert any("created not a valid date" in msg for msg in result)
        assert any("last_reviewed not a valid date" in msg for msg in result)

    def test_list_in_non_list_key_is_reported(self) -> None:
        """A list in a non-list key is reported."""
        meta = {**GOOD, "title": ["a", "b"]}
        result = frontmatter_problems(meta, path="doc.md")
        assert any("title is a list" in msg for msg in result)

    def test_scalar_in_list_key_is_reported(self) -> None:
        """A scalar in a list key is reported."""
        meta = {**GOOD, "covers": "not-a-list"}
        result = frontmatter_problems(meta, path="doc.md")
        assert any("covers is not a list" in msg for msg in result)


class TestPropertyFrontmatter:
    """Property-based tests using Hypothesis."""

    @given(
        st.text(min_size=1, max_size=50),
        st.dictionaries(
            st.text(min_size=1, max_size=20),
            st.one_of(st.text(max_size=50), st.lists(st.text(max_size=50))),
            min_size=0,
            max_size=30,
        ),
    )
    @pytest.mark.xfail(reason="BUG: TypeError unhashable type list in _check_type")
    @settings(max_examples=200, deadline=None)
    def test_no_crash_on_random_frontmatter(self, path: str, meta: dict) -> None:
        """Random frontmatter never raises."""
        result = frontmatter_problems(meta, path=path)
        assert isinstance(result, list)
        for msg in result:
            assert msg.startswith(f"{path}: ")

    @given(
        st.text(min_size=1, max_size=50),
        st.dictionaries(
            st.text(min_size=1, max_size=20),
            st.text(max_size=50),
            min_size=0,
            max_size=30,
        ),
    )
    @settings(max_examples=200, deadline=None)
    def test_no_crash_on_random_text_frontmatter(self, path: str, meta: dict) -> None:
        """Random text-only frontmatter never raises."""
        result = frontmatter_problems(meta, path=path)
        assert isinstance(result, list)
        for msg in result:
            assert msg.startswith(f"{path}: ")
