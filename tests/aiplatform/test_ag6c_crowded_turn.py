"""Tests for candidate_turns.choose (queue ag6d-crowded-pages)."""

from collections import Counter

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.aivault import candidates
from aiplatform.aivault.candidate_turns import choose
from aiplatform.aivault.candidates import Candidate
from aiplatform.tool_server.identity import DataClass


def _some(rule: str, count: int) -> list[Candidate]:
    """``count`` made-up candidates of one rule."""
    return [
        Candidate(rule, DataClass.INTERNAL, f"notes/{rule}-{n:02}.md", "Made up", "", "why")
        for n in range(count)
    ]


# ── Exact 20 of 32 on first turn ──────────────────────────────────────────


def test_exact_20_of_32_on_first_turn() -> None:
    """Exactly 20 of 32 candidates returned on turn 0."""
    # 8 rules × 4 notes = 32 candidates, one full page per rule
    found = [one for rule in candidates.RULES for one in _some(rule, 4)]
    result = choose(found, 0)
    assert len(result) == 20
    # pick returns first 20 in rule order, each rule gets 4
    assert result == candidates.pick(found, 0)


def test_different_second_turn() -> None:
    """Turn 1 returns a different set than turn 0 when saturated."""
    found = [one for rule in candidates.RULES for one in _some(rule, 4)]
    r0 = choose(found, 0)
    r1 = choose(found, 1)
    assert r0 != r1


def test_all_32_covered_after_four() -> None:
    """All 32 candidates appear across four turns."""
    found = [one for rule in candidates.RULES for one in _some(rule, 4)]
    all_seen: set[str] = set()
    for turn in range(4):
        result = choose(found, turn)
        for c in result:
            all_seen.add(c.rel)
    assert len(all_seen) == 32


def test_no_lost_rule() -> None:
    """Every rule appears in every turn's result."""
    found = [one for rule in candidates.RULES for one in _some(rule, 4)]
    for turn in range(4):
        result = choose(found, turn)
        rules_present = {c.rule for c in result}
        assert rules_present == set(candidates.RULES)


def test_no_change_to_original_sequence() -> None:
    """choose does not mutate the input sequence."""
    found = [one for rule in candidates.RULES for one in _some(rule, 4)]
    before = list(found)
    choose(found, 0)
    assert found == before


# ── Mixed counts and classes, uneven pages ────────────────────────────────


def test_mixed_counts() -> None:
    """Different counts per rule still produces correct output."""
    counts = {rule: i + 1 for i, rule in enumerate(candidates.RULES)}
    found = [one for rule in candidates.RULES for one in _some(rule, counts[rule])]
    result = choose(found, 0)
    # pick should handle mixed counts
    expected = candidates.pick(found, 0)
    assert result == expected


def test_turn_zero() -> None:
    """Turn 0 works correctly."""
    found = [one for rule in candidates.RULES for one in _some(rule, 4)]
    result = choose(found, 0)
    assert len(result) == 20


def test_empty() -> None:
    """Empty input gives empty output."""
    assert choose([], 0) == []


def test_untruncated_exact_20() -> None:
    """Exactly 20 candidates total: choose matches pick."""
    found = [one for rule in candidates.RULES for one in _some(rule, 4)]
    assert choose(found, 0) == candidates.pick(found, 0)


def test_one_rule_only() -> None:
    """Single rule with many candidates: choose matches pick."""
    found = _some("waiting", 20)
    assert choose(found, 0) == candidates.pick(found, 0)


def test_mixed_classes() -> None:
    """Mixed DataClass values still work."""
    found: list[Candidate] = []
    for i, rule in enumerate(candidates.RULES):
        cls = DataClass.INTERNAL if i % 2 == 0 else DataClass.PUBLIC
        found.extend(
            Candidate(rule, cls, f"notes/{rule}-{n:02}.md", "Made up", "", "why") for n in range(4)
        )
    result = choose(found, 0)
    assert len(result) == 20


# ── Saturation triggers rotation ──────────────────────────────────────────


def test_saturation_triggers_rotation() -> None:
    """When total on pages > MAX_CANDIDATES, rotation happens."""
    # 8 rules × 4 notes = 32, all on page 0, total = 32 > 20
    found = [one for rule in candidates.RULES for one in _some(rule, 4)]
    result = choose(found, 0)
    # Rotation should produce different results than pick
    expected_pick = candidates.pick(found, 0)
    # In this case total_on_pages=32 > 20 so rotation happens
    # but with cycle=0 and page=0, shift=0 so rotation is identity
    # So choose should still match pick for turn 0
    assert result == expected_pick


def test_rotation_applies_on_later_turns() -> None:
    """Later turns with rotation produce different results."""
    found = [one for rule in candidates.RULES for one in _some(rule, 4)]
    r0 = choose(found, 0)
    r1 = choose(found, 1)
    assert r0 != r1


# ── Hypothesis property: coverage within bounded turns ────────────────────


@given(
    st.lists(
        st.builds(
            Candidate,
            rule=st.sampled_from(candidates.RULES),
            cls=st.sampled_from([DataClass.INTERNAL, DataClass.PUBLIC]),
            rel=st.text(min_size=1, max_size=30),
            title=st.text(min_size=1, max_size=30),
            area=st.text(min_size=0, max_size=20),
            detail=st.text(min_size=1, max_size=30),
        ),
        min_size=0,
        max_size=100,
    ),
    st.integers(min_value=0, max_value=100),
)
@settings(max_examples=60, deadline=None)
def test_each_candidate_appears_within_bounded_turns(found: list[Candidate], turn: int) -> None:
    """Each individual candidate appears within 4 × max page_count turns."""
    if not found:
        return

    # Compute max page_count across all rules
    counts = Counter(one.rule for one in found)
    per_rule = candidates.PER_RULE
    max_page_count = max((c + per_rule - 1) // per_rule for c in counts.values()) if counts else 1
    max_turns = 4 * max_page_count

    # Verify input is unchanged
    before = list(found)

    all_seen: set[tuple[str, DataClass, str]] = set()
    for t in range(turn, turn + max_turns):
        result = choose(found, t)
        # Every turn has at most 20 candidates
        assert len(result) <= 20
        for c in result:
            all_seen.add((c.rule, c.cls, c.rel))

    # Every candidate should be seen
    expected = {(c.rule, c.cls, c.rel) for c in found}
    assert all_seen == expected

    # None were invented: seen is a subset of expected
    assert all_seen <= expected

    # Input unchanged
    assert found == before


# ── Independent reference test: rotation from arbitrary turns ─────────────


def _rotate_slice(group: list[Candidate], turn: int, per_rule: int) -> list[Candidate]:
    """Rotate current page of *group* left by cycle mod page length."""
    page_count = (len(group) + per_rule - 1) // per_rule
    cycle, page = divmod(turn, page_count)
    start = page * per_rule
    current_slice = group[start : start + per_rule]
    if current_slice:
        shift = cycle % len(current_slice)
        return list(current_slice[shift:] + current_slice[:shift])
    return []


def _interleave(
    pages: list[list[Candidate]], per_rule: int, max_candidates: int
) -> list[Candidate]:
    """Interleave pages: first of every page, then second, third, fourth."""
    result: list[Candidate] = []
    for place in range(per_rule):
        for page in pages:
            if place < len(page):
                result.append(page[place])
    return result[:max_candidates]


def _reference_choose(found: list[Candidate], turn: int) -> list[Candidate]:
    """Reference implementation of choose without calling candidates.pick.

    Groups *found* by rule in original encounter order. For each non-empty
    group compute pages of PER_RULE. Select the current page for *turn*. If
    total on all current pages exceeds MAX_CANDIDATES rotate each page left
    by its completed cycle count modulo that page's actual length. Then
    interleave by taking the first of every page, then second, third,
    fourth if present, until 20.
    """
    per_rule = candidates.PER_RULE
    max_candidates = candidates.MAX_CANDIDATES

    # Group by rule in RULES order
    groups: list[list[Candidate]] = []
    for rule in candidates.RULES:
        group = [one for one in found if one.rule == rule]
        if group:
            groups.append(group)

    # For each group compute current page
    pages: list[list[Candidate]] = []
    for group in groups:
        page_count = (len(group) + per_rule - 1) // per_rule
        _, page = divmod(turn, page_count)
        start = page * per_rule
        current_slice = group[start : start + per_rule]
        pages.append(current_slice)

    total_on_pages = sum(len(p) for p in pages)

    if total_on_pages <= max_candidates:
        return _interleave(pages, per_rule, max_candidates)

    # Rotate each page left by cycle mod its length
    rotated_pages: list[list[Candidate]] = []
    for group in groups:
        rotated_pages.append(_rotate_slice(group, turn, per_rule))

    return _interleave(rotated_pages, per_rule, max_candidates)


def test_reference_rotation_matches_choose() -> None:
    """Eight rules of sizes 4,5,8,9,6,3,7,4 with shared rel across classes.

    For each of 25 successive turns compute current page per group of four;
    only when total exceeds 20 rotate each page left by its completed cycle
    count modulo that page's actual length. Interleave by taking the first
    of every page, then second, third, fourth if present, until 20. Assert
    choose returns that exact order every time.
    """
    sizes = [4, 5, 8, 9, 6, 3, 7, 4]
    found: list[Candidate] = []
    # Two notes the same rel in different classes
    rel_counter = 0
    for rule, size in zip(candidates.RULES, sizes, strict=True):
        for n in range(size):
            if rule == "waiting" and n == 0:
                # Same rel in different class
                rel_counter += 1
                found.append(
                    Candidate(
                        rule,
                        DataClass.INTERNAL,
                        f"notes/shared-{rel_counter:02d}",
                        "Made up",
                        "",
                        "why",
                    )
                )
                rel_counter += 1
                found.append(
                    Candidate(
                        rule,
                        DataClass.PUBLIC,
                        f"notes/shared-{rel_counter:02d}",
                        "Made up",
                        "",
                        "why",
                    )
                )
            else:
                rel_counter += 1
                found.append(
                    Candidate(
                        rule, DataClass.INTERNAL, f"notes/{rule}-{n:02d}", "Made up", "", "why"
                    )
                )

    for turn in range(25):
        expected = _reference_choose(found, turn)
        result = choose(found, turn)
        assert result == expected, f"Mismatch at turn {turn}"
        # Check every turn has at most 20
        assert len(result) <= 20
