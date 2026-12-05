"""Tests for release versions and release notes (decision 228)."""

from datetime import date
from random import Random

import pytest

from aiplatform.release import version


class TestParse:
    """Tests for parse()."""

    @pytest.mark.parametrize(
        "tag, expected",
        [
            ("v2026.12.3", (2026, 12, 3)),
            ("2026.12.3", None),
            ("v2026.13.1", None),
            ("v2026.0.1", None),
            ("v2026.01.1", None),
            ("v2026.12.0", None),
            ("v2026.12.03", None),
            ("v2026.12.3-rc1", None),
        ],
    )
    def test_parse(self, tag, expected) -> None:
        """Parse valid and invalid release tags."""
        assert version.parse(tag) == expected


class TestNewest:
    """Tests for newest()."""

    def test_newest_by_number(self) -> None:
        """Newest tag is the one with the highest version number."""
        assert version.newest(["v2026.12.9", "v2026.12.10"]) == "v2026.12.10"

    def test_ignores_non_release_tags(self) -> None:
        """Non-release tags are ignored."""
        assert version.newest(["v2026.12.10", "latest", "abc"]) == "v2026.12.10"

    def test_empty_list(self) -> None:
        """Empty list returns None."""
        assert version.newest([]) is None

    def test_latest_only(self) -> None:
        """Only non-release tags returns None."""
        assert version.newest(["latest"]) is None


class TestNextVersion:
    """Tests for next_version()."""

    def test_no_tags(self) -> None:
        """No tags returns the first release of the month."""
        assert version.next_version([], date(2026, 12, 5)) == "v2026.12.1"

    def test_continues_month(self) -> None:
        """Continues the current month's numbering."""
        assert (
            version.next_version(["v2026.12.9", "v2026.12.10"], date(2026, 12, 5)) == "v2026.12.11"
        )

    def test_new_month_restarts(self) -> None:
        """A new month restarts numbering at 1."""
        assert version.next_version(["v2026.11.4"], date(2026, 12, 1)) == "v2026.12.1"

    def test_new_year(self) -> None:
        """A new year restarts numbering at 1."""
        assert version.next_version(["v2026.12.7"], date(2027, 1, 2)) == "v2027.1.1"

    def test_newer_month_continues(self) -> None:
        """A newer month continues its numbering."""
        assert version.next_version(["v2027.1.1"], date(2026, 12, 31)) == "v2027.1.2"


class TestNextVersionOracle:
    """Oracle property: next_version result parses and is strictly newer than all tags."""

    def test_oracle(self) -> None:
        """For 200 random cases, next_version is valid and strictly newer."""
        rng = Random(0)
        for _ in range(200):
            num_tags = rng.randint(0, 5)
            tags = []
            for _ in range(num_tags):
                y = rng.randint(2026, 2027)
                m = rng.randint(1, 12)
                n = rng.randint(1, 99)
                tags.append(f"v{y}.{m}.{n}")
            today = date(rng.randint(2026, 2027), rng.randint(1, 12), rng.randint(1, 28))
            result = version.next_version(tags, today)
            parsed = version.parse(result)
            assert parsed is not None
            for tag in tags:
                tp = version.parse(tag)
                if tp is not None:
                    assert parsed > tp


class TestDisplay:
    """Tests for display()."""

    def test_display_valid(self) -> None:
        """Valid tag is displayed without the v prefix."""
        assert version.display("v2026.12.3") == "2026.12.3"

    def test_display_invalid(self) -> None:
        """Invalid tag is returned unchanged."""
        assert version.display("abc") == "abc"


class TestPrNumbers:
    """Tests for pr_numbers()."""

    def test_pr_numbers(self) -> None:
        """Extracts PR numbers newest first, returns oldest first without repeats."""
        subjects = [
            "Merge pull request #12 from a/b",
            "Fix x (#11)",
            "Direct commit",
            "Again (#11)",
        ]
        assert version.pr_numbers(subjects) == [11, 12]


class TestNoteOf:
    """Tests for note_of()."""

    def test_release_note_line(self) -> None:
        """Extracts the release note from the body."""
        pr = {"body": "**Release note:** Shows versions", "title": "Title"}
        assert version.note_of(pr) == "Shows versions"

    def test_fallback_to_title(self) -> None:
        """Falls back to title when no release note line."""
        pr = {"body": "No release note here", "title": "Title"}
        assert version.note_of(pr) == "Title"

    def test_no_body(self) -> None:
        """Falls back to title when no body."""
        pr = {"title": "Title"}
        assert version.note_of(pr) == "Title"


class TestLabelsOf:
    """Tests for labels_of()."""

    def test_string_labels(self) -> None:
        """Accepts string labels."""
        pr = {"labels": ["fix"]}
        assert version.labels_of(pr) == {"fix"}

    def test_dict_labels(self) -> None:
        """Accepts dict labels with name key."""
        pr = {"labels": [{"name": "fix"}]}
        assert version.labels_of(pr) == {"fix"}


class TestReleaseNotes:
    """Tests for release_notes()."""

    def test_feature_and_fix_order(self) -> None:
        """Feature section comes before Fixes section."""
        prs = [
            {
                "number": 1,
                "title": "Feature",
                "body": "**Release note:** Feature",
                "labels": ["feature"],
            },
            {"number": 2, "title": "Fix", "body": "**Release note:** Fix", "labels": ["fix"]},
        ]
        result = version.release_notes(prs)
        lines = result.splitlines()
        assert lines.index("### New") < lines.index("### Fixes")
        assert " (#1)" in result
        assert " (#2)" in result

    def test_feature_and_fix_label_once(self) -> None:
        """PR with both feature and fix labels appears once under New."""
        prs = [
            {
                "number": 1,
                "title": "Both",
                "body": "**Release note:** Both",
                "labels": ["feature", "fix"],
            },
        ]
        result = version.release_notes(prs)
        assert result.count("Both") == 1
        assert "### New" in result

    def test_migration_label(self) -> None:
        """Migration label adds database change warning."""
        prs = [
            {
                "number": 1,
                "title": "Migrate",
                "body": "**Release note:** Migrate",
                "labels": ["migration"],
            },
        ]
        result = version.release_notes(prs)
        assert "**Includes a database change.**" in result

    def test_internal_pr_excluded(self) -> None:
        """Internal PRs are excluded and show behind-the-scenes message."""
        prs = [
            {
                "number": 1,
                "title": "Internal",
                "body": "**Release note:** Internal",
                "labels": ["internal"],
            },
        ]
        result = version.release_notes(prs)
        assert "Internal" not in result
        assert "Behind-the-scenes" in result

    def test_result_ends_with_newline(self) -> None:
        """Result always ends with one newline."""
        prs = [
            {
                "number": 1,
                "title": "T",
                "body": "**Release note:** T",
                "labels": ["fix"],
            },
        ]
        result = version.release_notes(prs)
        assert result.endswith("\n")


def test_an_empty_release_note_placeholder_falls_back_to_the_title() -> None:
    """The PR template's unfilled placeholder is not a note."""
    pr = {"body": "Release note: <!-- one line -->", "title": "Title"}
    assert version.note_of(pr) == "Title"


def test_warnings_lead_and_internal_changes_are_left_out_of_mixed_notes() -> None:
    """The migration warning is the first line; an internal PR among others is not listed."""
    prs = [
        {"number": 1, "title": "CI", "body": "", "labels": ["internal", "migration"]},
        {"number": 2, "title": "Shown", "body": "", "labels": ["fix"]},
    ]
    result = version.release_notes(prs)
    assert result.splitlines()[0] == "**Includes a database change.**"
    assert "CI" not in result
    assert "Behind-the-scenes" not in result
    assert result.endswith("(#2)\n")
