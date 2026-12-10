"""Tests for checklist_problems in conformance.py."""

from aiplatform.development.conformance import checklist_problems


class TestD1FullPass:
    """Full D1 list passes for G2."""

    def test_full_d1_passes_for_g2(self) -> None:
        """All D1 lines checked returns no problems."""
        lines = "\n".join(f"- [x] {i}. item {i}" for i in range(1, 8))
        md = f"## D1 checklist\n{lines}"
        assert checklist_problems(md, gate="G2", risk_class="R1") == []


class TestD1MissingLine:
    """Missing line 4 gives unchecked: 4."""

    def test_missing_line_4(self) -> None:
        """Missing line 4 returns unchecked: 4."""
        lines = "\n".join(f"- [x] {i}. item {i}" for i in range(1, 8) if i != 4)
        md = f"## D1 checklist\n{lines}"
        assert checklist_problems(md, gate="G2", risk_class="R1") == ["unchecked: 4"]


class TestD1Unchecked:
    """Unchecked line 4 is reported."""

    def test_unchecked_line_4(self) -> None:
        """Line 4 with [ ] bracket is unchecked."""
        lines = "\n".join(f"- [x] {i}. item {i}" for i in range(1, 8) if i != 4)
        lines += "\n- [ ] 4. item 4"
        md = f"## D1 checklist\n{lines}"
        assert checklist_problems(md, gate="G2", risk_class="R1") == ["unchecked: 4"]


class TestNoSection:
    """No section gives no D1 checklist."""

    def test_no_d1_section(self) -> None:
        """No D1 checklist section returns no D1 checklist."""
        md = "## Other section\nsome content"
        assert checklist_problems(md, gate="G2", risk_class="R1") == ["no D1 checklist"]


class TestG3WithR1:
    """G3 with R1 passes without line 9 and fails without line 10."""

    def test_g3_r1_passes_without_line_9(self) -> None:
        """G3 R1 without line 9 passes (line 9 not required)."""
        lines = "\n".join(f"- [x] {i}. item {i}" for i in range(1, 12) if i != 9)
        md = f"## D2 checklist\n{lines}"
        assert checklist_problems(md, gate="G3", risk_class="R1") == []

    def test_g3_r1_fails_without_line_10(self) -> None:
        """G3 R1 without line 10 fails."""
        lines = "\n".join(f"- [x] {i}. item {i}" for i in range(1, 12) if i != 10)
        md = f"## D2 checklist\n{lines}"
        assert checklist_problems(md, gate="G3", risk_class="R1") == ["unchecked: 10"]


class TestG3WithR2:
    """G3 with R2 needs line 9."""

    def test_g3_r2_needs_line_9(self) -> None:
        """G3 R2 without line 9 fails."""
        lines = "\n".join(f"- [x] {i}. item {i}" for i in range(1, 12) if i != 9)
        md = f"## D2 checklist\n{lines}"
        assert checklist_problems(md, gate="G3", risk_class="R2") == ["unchecked: 9"]


class TestHeadingCaseInsensitive:
    """Heading match is case-insensitive."""

    def test_heading_case_insensitive(self) -> None:
        """Mixed-case heading matches."""
        lines = "\n".join(f"- [x] {i}. item {i}" for i in range(1, 8))
        md = f"## D1 Checklist\n{lines}"
        assert checklist_problems(md, gate="G2", risk_class="R1") == []


class TestLinesOutsideSection:
    """Lines outside the section do not count."""

    def test_lines_outside_section_not_counted(self) -> None:
        """Lines before the section heading are ignored."""
        md = "- [x] 1. item 1\n## D1 checklist\n- [x] 2. item 2\n- [x] 3. item 3"
        assert checklist_problems(md, gate="G2", risk_class="R1") == [
            "unchecked: 1",
            "unchecked: 4",
            "unchecked: 5",
            "unchecked: 6",
            "unchecked: 7",
        ]


class TestGateG4:
    """Gate G4 raises ValueError."""

    def test_gate_g4_raises_value_error(self) -> None:
        """Invalid gate raises ValueError."""
        try:
            checklist_problems("", gate="G4", risk_class="R1")
        except ValueError as e:
            assert "G4" in str(e)
        else:
            raise AssertionError("Expected ValueError")


class TestEdgeCases:
    """Edge cases: no text after dot, numbers above limit, duplicates."""

    def test_no_text_after_dot(self) -> None:
        """- [x] 3. with no text does not count."""
        lines = "\n".join(f"- [x] {i}. item {i}" for i in range(1, 8) if i != 3)
        lines += "\n- [x] 3."
        md = f"## D1 checklist\n{lines}"
        assert checklist_problems(md, gate="G2", risk_class="R1") == ["unchecked: 3"]

    def test_numbers_above_limit_ignored(self) -> None:
        """Numbers above the limit are ignored."""
        lines = "\n".join(f"- [x] {i}. item {i}" for i in range(1, 8))
        lines += "\n- [x] 100. item 100"
        md = f"## D1 checklist\n{lines}"
        assert checklist_problems(md, gate="G2", risk_class="R1") == []

    def test_duplicate_numbers_count_once(self) -> None:
        """Duplicate numbers count once."""
        lines = "\n".join(f"- [x] {i}. item {i}" for i in range(1, 8))
        lines += "\n- [x] 3. duplicate"
        md = f"## D1 checklist\n{lines}"
        assert checklist_problems(md, gate="G2", risk_class="R1") == []
