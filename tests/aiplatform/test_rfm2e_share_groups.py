"""Tests for the shared _build_records grouping and building logic."""

from __future__ import annotations

from aiplatform.jobs.scan_parse import _build_records, mypy_records, ruff_records


def _make_ruff_lines(lines: list[str]) -> str:
    """Join lines into a ruff-style output string."""
    return "\n".join(lines) + "\n" if lines else ""


def _make_mypy_lines(lines: list[str]) -> str:
    """Join lines into a mypy-style output string."""
    return "\n".join(lines) + "\n" if lines else ""


class TestBuildRecordsRuff:
    """Shared _build_records with ruff scoring strategy."""

    def test_twelve_diagnostics_order_and_count(self) -> None:
        """Twelve distinct diagnostics across one path/code produce one record."""
        evidence_lines = [f"a.py:{i}:1: E501 line too long {i}" for i in range(1, 13)]
        groups: dict[tuple[str, str], dict[str, object]] = {
            ("a.py", "E501"): {
                "path": "a.py",
                "code": "E501",
                "title": "line too long 1",
                "evidence_order": list(evidence_lines),
                "evidence_set": set(evidence_lines),
            },
        }
        records = _build_records(groups, "ruff", lambda c: ("readability", 2, 5, 1, 1), "test-repo")
        assert len(records) == 1
        assert records[0].detail == "12 places"
        assert len(records[0].evidence) == 10

    def test_first_title_preserved(self) -> None:
        """The first-seen title is kept, not overwritten by later lines."""
        groups: dict[tuple[str, str], dict[str, object]] = {
            ("a.py", "E501"): {
                "path": "a.py",
                "code": "E501",
                "title": "first message",
                "evidence_order": ["a.py:1:1: E501 first message"],
                "evidence_set": {"a.py:1:1: E501 first message"},
            },
        }
        records = _build_records(groups, "ruff", lambda c: ("readability", 2, 5, 1, 1), "test-repo")
        assert records[0].title == "first message"

    def test_first_ten_evidence_items(self) -> None:
        """Exactly ten evidence items are kept from first-seen order."""
        evidence_lines = [f"a.py:{i}:1: E501 m{i}" for i in range(1, 15)]
        groups: dict[tuple[str, str], dict[str, object]] = {
            ("a.py", "E501"): {
                "path": "a.py",
                "code": "E501",
                "title": "msg",
                "evidence_order": list(evidence_lines),
                "evidence_set": set(evidence_lines),
            },
        }
        records = _build_records(groups, "ruff", lambda c: ("readability", 2, 5, 1, 1), "test-repo")
        assert len(records[0].evidence) == 10
        expected_evidence = tuple(f"a.py:{i}:1: E501 m{i}" for i in range(1, 11))
        assert records[0].evidence == expected_evidence

    def test_repeats_dedup_evidence(self) -> None:
        """Duplicate evidence lines are not counted twice."""
        groups: dict[tuple[str, str], dict[str, object]] = {
            ("a.py", "E501"): {
                "path": "a.py",
                "code": "E501",
                "title": "msg",
                "evidence_order": [
                    "a.py:1:1: E501 same",
                    "a.py:1:1: E501 same",
                    "a.py:2:1: E501 same",
                ],
                "evidence_set": {
                    "a.py:1:1: E501 same",
                    "a.py:2:1: E501 same",
                },
            },
        }
        records = _build_records(groups, "ruff", lambda c: ("readability", 2, 5, 1, 1), "test-repo")
        assert records[0].detail == "2 places"
        assert len(records[0].evidence) == 2

    def test_other_path_second_code_interleaved(self) -> None:
        """Different path and different code produce separate records."""
        groups: dict[tuple[str, str], dict[str, object]] = {
            ("a.py", "E501"): {
                "path": "a.py",
                "code": "E501",
                "title": "msg1",
                "evidence_order": ["a.py:1:1: E501 msg1"],
                "evidence_set": {"a.py:1:1: E501 msg1"},
            },
            ("b.py", "F401"): {
                "path": "b.py",
                "code": "F401",
                "title": "msg2",
                "evidence_order": ["b.py:1:1: F401 msg2"],
                "evidence_set": {"b.py:1:1: F401 msg2"},
            },
        }
        records = _build_records(groups, "ruff", lambda c: ("readability", 2, 5, 1, 1), "test-repo")
        assert len(records) == 2
        assert records[0].location == "a.py"
        assert records[1].location == "b.py"

    def test_tool_specific_scores_ruff(self) -> None:
        """Ruff scores are applied through the score_fn."""
        groups: dict[tuple[str, str], dict[str, object]] = {
            ("a.py", "S105"): {
                "path": "a.py",
                "code": "S105",
                "title": "msg",
                "evidence_order": ["a.py:1:1: S105 msg"],
                "evidence_set": {"a.py:1:1: S105 msg"},
            },
        }
        records = _build_records(groups, "ruff", lambda c: ("security", 4, 3, 2, 2), "test-repo")
        assert records[0].category == "security"
        assert records[0].severity == 4
        assert records[0].confidence == 3
        assert records[0].blast_radius == 2
        assert records[0].effort == 2
        assert records[0].rule == "ruff:S105"


class TestBuildRecordsMypy:
    """Shared _build_records with mypy scoring strategy."""

    def test_mypy_twelve_diagnostics(self) -> None:
        """Twelve distinct mypy diagnostics produce one record."""
        evidence_lines = [f"a.py:{i}: error: msg{i} [assignment]" for i in range(1, 13)]
        groups: dict[tuple[str, str], dict[str, object]] = {
            ("a.py", "assignment"): {
                "path": "a.py",
                "code": "assignment",
                "title": "msg1",
                "evidence_order": list(evidence_lines),
                "evidence_set": set(evidence_lines),
            },
        }
        records = _build_records(groups, "mypy", lambda c: ("bug", 3, 4, 2, 2), "test-repo")
        assert len(records) == 1
        assert records[0].detail == "12 places"
        assert len(records[0].evidence) == 10

    def test_mypy_scores(self) -> None:
        """Mypy always returns bug category with scores 3,4,2,2."""
        groups: dict[tuple[str, str], dict[str, object]] = {
            ("a.py", "misc"): {
                "path": "a.py",
                "code": "misc",
                "title": "msg",
                "evidence_order": ["a.py:1: error: msg"],
                "evidence_set": {"a.py:1: error: msg"},
            },
        }
        records = _build_records(groups, "mypy", lambda c: ("bug", 3, 4, 2, 2), "test-repo")
        assert records[0].category == "bug"
        assert records[0].severity == 3
        assert records[0].confidence == 4
        assert records[0].blast_radius == 2
        assert records[0].effort == 2
        assert records[0].rule == "mypy:misc"


class TestEndToEndRuff:
    """End-to-end ruff_records still works after refactoring."""

    def test_ruff_twelve_places_order_title_evidence(self) -> None:
        """Full ruff_records with 12 lines: order, count, title, evidence."""
        lines = [f"a.py:{i}:1: E501 msg{i}" for i in range(1, 13)]
        text = _make_ruff_lines(lines)
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].detail == "12 places"
        assert records[0].title == "msg1"
        expected_evidence = tuple(f"a.py:{i}:1: E501 msg{i}" for i in range(1, 11))
        assert records[0].evidence == expected_evidence

    def test_ruff_fingerprint_stable_with_line_shift(self) -> None:
        """Shifting line numbers does not change ruff fingerprints."""
        text1 = _make_ruff_lines(
            [
                "a.py:1:1: E501 line too long",
                "a.py:2:1: E501 line too long again",
            ]
        )
        text2 = _make_ruff_lines(
            [
                "a.py:6:1: E501 line too long",
                "a.py:7:1: E501 line too long again",
            ]
        )
        records1 = ruff_records(text1, "test-repo")
        records2 = ruff_records(text2, "test-repo")
        assert len(records1) == len(records2) == 1
        assert records1[0].fingerprint == records2[0].fingerprint

    def test_ruff_multiple_paths_codes_interleaved(self) -> None:
        """Multiple paths and codes interleaved produce correct records."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: E501 msg1",
                "b.py:1:1: F401 msg2",
                "a.py:2:1: E501 msg3",
                "b.py:2:1: F401 msg4",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 2
        # First-seen order: a.py:E501 first, then b.py:F401
        assert records[0].location == "a.py"
        assert records[0].rule == "ruff:E501"
        assert records[1].location == "b.py"
        assert records[1].rule == "ruff:F401"


class TestEndToEndMypy:
    """End-to-end mypy_records still works after refactoring."""

    def test_mypy_twelve_places_order_title_evidence(self) -> None:
        """Full mypy_records with 12 lines: order, count, title, evidence."""
        lines = [f"a.py:{i}: error: msg{i} [assignment]" for i in range(1, 13)]
        text = _make_mypy_lines(lines)
        records = mypy_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].detail == "12 places"
        assert records[0].title == "msg1"
        expected_evidence = tuple(f"a.py:{i}: error: msg{i} [assignment]" for i in range(1, 11))
        assert records[0].evidence == expected_evidence

    def test_mypy_fingerprint_stable_with_line_shift(self) -> None:
        """Shifting line numbers does not change mypy fingerprints."""
        text1 = _make_mypy_lines(
            [
                "a.py:1: error: Incompatible types [assignment]",
            ]
        )
        text2 = _make_mypy_lines(
            [
                "a.py:10: error: Incompatible types [assignment]",
            ]
        )
        records1 = mypy_records(text1, "test-repo")
        records2 = mypy_records(text2, "test-repo")
        assert len(records1) == len(records2) == 1
        assert records1[0].fingerprint == records2[0].fingerprint

    def test_mypy_multiple_paths_codes_interleaved(self) -> None:
        """Multiple paths and codes interleaved produce correct records."""
        text = _make_mypy_lines(
            [
                "a.py:1: error: msg1 [assignment]",
                "b.py:1: error: msg2 [return-value]",
                "a.py:2: error: msg3 [assignment]",
                "b.py:2: error: msg4 [return-value]",
            ]
        )
        records = mypy_records(text, "test-repo")
        assert len(records) == 2
        assert records[0].location == "a.py"
        assert records[0].rule == "mypy:assignment"
        assert records[1].location == "b.py"
        assert records[1].rule == "mypy:return-value"


class TestInterleavedDiagnostics:
    """At least 12 distinct diagnostics across one path/code with repeats,
    another path, and a second code interleaved.
    """

    def test_ruff_interleaved_12_diagnostics(self) -> None:
        """12 ruff lines: path A code E501 repeated, path B code F401, interleaved."""
        lines = [
            "a.py:1:1: E501 msg1",
            "a.py:2:1: E501 msg2",
            "b.py:1:1: F401 msg3",
            "a.py:3:1: E501 msg4",
            "b.py:2:1: F401 msg5",
            "a.py:4:1: E501 msg6",
            "a.py:5:1: E501 msg7",
            "a.py:6:1: E501 msg8",
            "b.py:3:1: F401 msg9",
            "a.py:7:1: E501 msg10",
            "a.py:8:1: E501 msg11",
            "a.py:9:1: E501 msg12",
        ]
        text = _make_ruff_lines(lines)
        records = ruff_records(text, "test-repo")
        assert len(records) == 2
        # a.py:E501 first (first-seen order)
        assert records[0].location == "a.py"
        assert records[0].rule == "ruff:E501"
        # a.py has 8 lines (msg1,2,4,6,7,8,10,11,12 = 9 lines)
        assert records[0].detail == "9 places"
        assert len(records[0].evidence) == 9
        # b.py:F401 second
        assert records[1].location == "b.py"
        assert records[1].rule == "ruff:F401"
        assert records[1].detail == "3 places"
        assert len(records[1].evidence) == 3

    def test_mypy_interleaved_12_diagnostics(self) -> None:
        """12 mypy lines: path A code assignment repeated, path B code return-value, interleaved."""
        lines = [
            "a.py:1: error: msg1 [assignment]",
            "a.py:2: error: msg2 [assignment]",
            "b.py:1: error: msg3 [return-value]",
            "a.py:3: error: msg4 [assignment]",
            "b.py:2: error: msg5 [return-value]",
            "a.py:4: error: msg6 [assignment]",
            "a.py:5: error: msg7 [assignment]",
            "a.py:6: error: msg8 [assignment]",
            "b.py:3: error: msg9 [return-value]",
            "a.py:7: error: msg10 [assignment]",
            "a.py:8: error: msg11 [assignment]",
            "a.py:9: error: msg12 [assignment]",
        ]
        text = _make_mypy_lines(lines)
        records = mypy_records(text, "test-repo")
        assert len(records) == 2
        assert records[0].location == "a.py"
        assert records[0].rule == "mypy:assignment"
        # a.py has 9 lines (msg1,2,4,6,7,8,10,11,12)
        assert records[0].detail == "9 places"
        assert len(records[0].evidence) == 9
        assert records[1].location == "b.py"
        assert records[1].rule == "mypy:return-value"
        assert records[1].detail == "3 places"
        assert len(records[1].evidence) == 3
