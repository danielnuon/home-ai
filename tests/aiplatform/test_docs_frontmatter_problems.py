"""Tests for frontmatter_problems in docs_checks."""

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
    """Tests that valid frontmatter produces no problems."""

    def test_good_frontmatter_is_clean(self):
        """GOOD frontmatter produces an empty list of problems."""
        assert frontmatter_problems(GOOD, path="test.md") == []

    def test_prd_with_prd_id_is_clean(self):
        """A prd with id PRD-1 is fine (only ADRs check the id)."""
        prd = dict(GOOD)
        prd["type"] = "prd"
        prd["id"] = "PRD-1"
        assert frontmatter_problems(prd, path="test.md") == []


class TestMissingKeys:
    """Tests for missing required keys."""

    def test_missing_title(self):
        """Missing title gives a missing key message."""
        meta = dict(GOOD)
        del meta["title"]
        result = frontmatter_problems(meta, path="test.md")
        assert result == ["test.md: missing title"]

    def test_missing_type(self):
        """Missing type is reported once and the ADR id is not checked."""
        meta = dict(GOOD)
        del meta["type"]
        result = frontmatter_problems(meta, path="test.md")
        assert result == ["test.md: missing type"]

    def test_missing_multiple_keys(self):
        """Multiple missing keys are reported in REQUIRED_KEYS order."""
        meta = dict(GOOD)
        del meta["title"]
        del meta["status"]
        result = frontmatter_problems(meta, path="test.md")
        assert result == ["test.md: missing title", "test.md: missing status"]


class TestBadValues:
    """Tests for invalid field values."""

    def test_bad_type(self):
        """Bad type gives one message."""
        meta = dict(GOOD)
        meta["type"] = "bad"
        result = frontmatter_problems(meta, path="test.md")
        assert len(result) == 1
        assert "test.md: type not in" in result[0]

    def test_bad_status(self):
        """Bad status gives one message."""
        meta = dict(GOOD)
        meta["status"] = "bad"
        result = frontmatter_problems(meta, path="test.md")
        assert len(result) == 1
        assert "test.md: status not in" in result[0]

    def test_bad_date(self):
        """Bad date format gives one message."""
        meta = dict(GOOD)
        meta["created"] = "2026-1-4"
        result = frontmatter_problems(meta, path="test.md")
        assert len(result) == 1
        assert "test.md: created does not match DATE" in result[0]

    def test_cadence_zero(self):
        """Cadence '0' gives one message."""
        meta = dict(GOOD)
        meta["review_cadence_days"] = "0"
        result = frontmatter_problems(meta, path="test.md")
        assert len(result) == 1
        assert "test.md: review_cadence_days must be positive" in result[0]

    def test_cadence_negative(self):
        """Cadence '-3' gives one message."""
        meta = dict(GOOD)
        meta["review_cadence_days"] = "-3"
        result = frontmatter_problems(meta, path="test.md")
        assert len(result) == 1
        assert "test.md: review_cadence_days must be positive" in result[0]

    def test_cadence_non_numeric(self):
        """Cadence 'x' gives one message."""
        meta = dict(GOOD)
        meta["review_cadence_days"] = "x"
        result = frontmatter_problems(meta, path="test.md")
        assert len(result) == 1
        assert "test.md: review_cadence_days must be a positive integer" in result[0]

    def test_bad_data_class(self):
        """Bad data_class gives one message."""
        meta = dict(GOOD)
        meta["data_class"] = "bad"
        result = frontmatter_problems(meta, path="test.md")
        assert len(result) == 1
        assert "test.md: data_class must be public, internal, or restricted" in result[0]

    def test_bad_adr_id(self):
        """ADR id ADR-7 gives one message."""
        meta = dict(GOOD)
        meta["id"] = "ADR-7"
        result = frontmatter_problems(meta, path="test.md")
        assert len(result) == 1
        assert "test.md: id does not match ADR_ID" in result[0]

    def test_covers_not_a_list(self):
        """covers: 'src' (not a list) gives one message."""
        meta = dict(GOOD)
        meta["covers"] = "src"
        result = frontmatter_problems(meta, path="test.md")
        assert len(result) == 1
        assert "test.md: covers must be a list" in result[0]

    def test_title_is_a_list(self):
        """title: ['a'] (a list) gives one message."""
        meta = dict(GOOD)
        meta["title"] = ["a"]
        result = frontmatter_problems(meta, path="test.md")
        assert len(result) == 1
        assert "test.md: title must not be a list" in result[0]


class TestEdgeCases:
    """Edge case tests for frontmatter_problems."""

    def test_cadence_leading_zeros(self):
        """Cadence '007' is a positive integer (7)."""
        meta = dict(GOOD)
        meta["review_cadence_days"] = "007"
        result = frontmatter_problems(meta, path="test.md")
        assert result == []

    def test_created_invalid_date_format(self):
        """Created '2026-02-30' matches DATE (format only, no calendar check)."""
        meta = dict(GOOD)
        meta["created"] = "2026-02-30"
        result = frontmatter_problems(meta, path="test.md")
        assert result == []

    def test_multiple_problems_in_order(self):
        """Several problems come in the docstring's order."""
        meta = dict(GOOD)
        meta["type"] = "adr"
        meta["status"] = "bad"
        meta["created"] = "2026-1-4"
        meta["last_reviewed"] = "2026-1-4"
        meta["review_cadence_days"] = "0"
        meta["data_class"] = "bad"
        meta["id"] = "ADR-7"
        result = frontmatter_problems(meta, path="test.md")
        assert len(result) == 6
        assert result[0].startswith("test.md: status not in")
        assert "created does not match DATE" in result[1]
        assert "last_reviewed does not match DATE" in result[2]
        assert "review_cadence_days must be positive" in result[3]
        assert "data_class must be" in result[4]
        assert "id does not match ADR_ID" in result[5]
