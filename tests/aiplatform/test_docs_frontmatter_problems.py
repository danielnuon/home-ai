"""Tests for frontmatter_problems (spec 19.6, 19.7, 22.9; decision 235)."""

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


class TestMissingKeys:
    """Each missing required key produces one message."""

    def test_missing_id(self) -> None:
        """Missing id reports missing id."""
        meta = {k: v for k, v in GOOD.items() if k != "id"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: missing id"]

    def test_missing_title(self) -> None:
        """Missing title reports missing title."""
        meta = {k: v for k, v in GOOD.items() if k != "title"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: missing title"]

    def test_missing_type(self) -> None:
        """Missing type reports missing type and skips ADR id check."""
        meta = {k: v for k, v in GOOD.items() if k != "type"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: missing type"]

    def test_missing_all_required_keys(self) -> None:
        """Missing all required keys reports each one in order."""
        result = frontmatter_problems({}, path="doc.md")
        assert result == [
            f"doc.md: missing {k}"
            for k in (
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
            )
        ]


class TestBadType:
    """Invalid type value is reported."""

    def test_bad_type(self) -> None:
        """Type not in DOC_TYPES is reported."""
        meta = {**GOOD, "type": "invalid"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: type not in DOC_TYPES"]


class TestBadStatus:
    """Invalid status value is reported."""

    def test_bad_status(self) -> None:
        """Status not in DOC_STATUSES is reported."""
        meta = {**GOOD, "status": "bogus"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: status not in DOC_STATUSES"]


class TestBadDate:
    """Dates not matching DATE format are reported."""

    def test_bad_date_format(self) -> None:
        """Created with bad format is reported."""
        meta = {**GOOD, "created": "2026-1-4"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: created not a valid date"]

    def test_bad_last_reviewed_date(self) -> None:
        """last_reviewed with bad format is reported."""
        meta = {**GOOD, "last_reviewed": "2026-1-4"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: last_reviewed not a valid date"]

    def test_valid_date_format_with_invalid_calendar(self) -> None:
        """2026-02-30 matches DATE format (no calendar check)."""
        meta = {**GOOD, "created": "2026-02-30"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == []


class TestBadCadence:
    """review_cadence_days must be a positive integer string."""

    def test_cadence_zero(self) -> None:
        """Cadence '0' is not positive."""
        meta = {**GOOD, "review_cadence_days": "0"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: review_cadence_days not a positive integer"]

    def test_cadence_negative(self) -> None:
        """Cadence '-3' is not positive."""
        meta = {**GOOD, "review_cadence_days": "-3"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: review_cadence_days not a positive integer"]

    def test_cadence_non_numeric(self) -> None:
        """Cadence 'x' is not a positive integer."""
        meta = {**GOOD, "review_cadence_days": "x"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: review_cadence_days not a positive integer"]

    def test_cadence_int_lookalikes(self) -> None:
        """Strings int() accepts but are not plain ASCII digits are refused."""
        for value in ("+7", " 7", "7_0", "\u0663"):
            meta = {**GOOD, "review_cadence_days": value}
            result = frontmatter_problems(meta, path="doc.md")
            assert result == ["doc.md: review_cadence_days not a positive integer"], value

    def test_cadence_leading_zeros(self) -> None:
        """Cadence '007' is a positive integer (7)."""
        meta = {**GOOD, "review_cadence_days": "007"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == []


class TestBadDataClass:
    """data_class must be one of public, internal, restricted."""

    def test_bad_data_class(self) -> None:
        """data_class not in allowed values is reported."""
        meta = {**GOOD, "data_class": "unknown"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: data_class not one of public, internal, restricted"]


class TestBadAdId:
    """ADR ids must match ADR_ID pattern."""

    def test_bad_adr_id(self) -> None:
        """ADR-7 does not match ADR_ID (needs 4 digits)."""
        meta = {**GOOD, "id": "ADR-7"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: id does not match ADR_ID"]

    def test_prd_id_is_fine(self) -> None:
        """PRD-1 is fine (only ADRs check the id)."""
        meta = {**GOOD, "id": "PRD-1", "type": "prd"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == []


class TestListKeys:
    """LIST_KEYS values must be lists; other keys must not be lists."""

    def test_covers_not_a_list(self) -> None:
        """Covers as a string is not a list."""
        meta = {**GOOD, "covers": "src"}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: covers is not a list"]

    def test_title_is_a_list(self) -> None:
        """Title as a list is not allowed."""
        meta = {**GOOD, "title": ["a"]}
        result = frontmatter_problems(meta, path="doc.md")
        assert result == ["doc.md: title is a list"]


class TestMultipleProblems:
    """Several problems are reported in the docstring's order."""

    def test_multiple_problems_ordered(self) -> None:
        """Multiple problems appear in the specified order."""
        meta = {
            "id": "ADR-7",
            "type": "bogus",
            "status": "bogus",
            "created": "2026-1-4",
            "last_reviewed": "2026-1-4",
            "review_cadence_days": "0",
            "data_class": "unknown",
            "covers": "src",
            "title": ["a"],
        }
        result = frontmatter_problems(meta, path="doc.md")
        assert result == [
            "doc.md: missing owner_role",
            "doc.md: missing approver",
            "doc.md: type not in DOC_TYPES",
            "doc.md: status not in DOC_STATUSES",
            "doc.md: created not a valid date",
            "doc.md: last_reviewed not a valid date",
            "doc.md: review_cadence_days not a positive integer",
            "doc.md: data_class not one of public, internal, restricted",
            "doc.md: covers is not a list",
            "doc.md: title is a list",
        ]

    def test_multiple_problems_with_all_keys_present(self) -> None:
        """Multiple problems with all keys present appear in order."""
        meta = {
            "id": "ADR-7",
            "title": "T",
            "type": "bogus",
            "status": "bogus",
            "owner_role": "ARC-1",
            "approver": "owner",
            "created": "2026-1-4",
            "last_reviewed": "2026-1-4",
            "review_cadence_days": "0",
            "data_class": "unknown",
            "covers": "src",
            "supersedes": [],
        }
        result = frontmatter_problems(meta, path="doc.md")
        assert result == [
            "doc.md: type not in DOC_TYPES",
            "doc.md: status not in DOC_STATUSES",
            "doc.md: created not a valid date",
            "doc.md: last_reviewed not a valid date",
            "doc.md: review_cadence_days not a positive integer",
            "doc.md: data_class not one of public, internal, restricted",
            "doc.md: covers is not a list",
        ]
