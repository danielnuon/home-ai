"""Tests for candidates.pick (queue task ag6-candidate-pick)."""

import math

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.aivault import candidates
from aiplatform.aivault.candidates import Candidate, pick
from aiplatform.tool_server.identity import DataClass


def _some(rule: str, count: int) -> list[Candidate]:
    """``count`` made-up candidates of one rule."""
    return [
        Candidate(rule, DataClass.INTERNAL, f"notes/{rule}-{n:02}.md", "Made up", "", "why")
        for n in range(count)
    ]


def test_rules_take_turns_in_their_own_order() -> None:
    """The order of RULES counts, not the order of the input."""
    soon, waiting = _some("due_soon", 2), _some("waiting", 2)
    assert pick(soon + waiting, 0) == [waiting[0], soon[0], waiting[1], soon[1]]


def test_a_shorter_rule_drops_out() -> None:
    """A rule with nothing left is passed over, and the others go on."""
    waiting, quiet = _some("waiting", 1), _some("quiet", 3)
    assert pick(waiting + quiet, 0) == [waiting[0], *quiet]


def test_pages_turn_and_start_again() -> None:
    """Ten candidates of one rule: 4, 4, 2, then the first page again."""
    found = _some("quiet", 10)
    assert [pick(found, turn) for turn in range(4)] == [found[:4], found[4:8], found[8:], found[:4]]


def test_a_full_page_is_the_only_page() -> None:
    """Exactly PER_RULE candidates have no second, empty page."""
    found = _some("quiet", candidates.PER_RULE)
    assert pick(found, 1) == found


def test_every_rule_gets_a_place() -> None:
    """Five for each rule: 20 at turn 0, two or more of each; at turn 1 the fifth of each."""
    by_rule = {rule: _some(rule, 5) for rule in candidates.RULES}
    found = [one for some in by_rule.values() for one in some]
    first = pick(found, 0)
    assert len(first) == candidates.MAX_CANDIDATES
    assert all(sum(one.rule == rule for one in first) >= 2 for rule in candidates.RULES)
    assert pick(found, 1) == [by_rule[rule][4] for rule in candidates.RULES]


def test_each_rule_has_its_own_pages() -> None:
    """At turn 1 a rule with one page shows it again beside another rule's second page."""
    waiting, quiet = _some("waiting", 1), _some("quiet", 5)
    assert pick(waiting + quiet, 1) == [waiting[0], quiet[4]]


def test_nothing_in_nothing_out() -> None:
    """No candidates give an empty list."""
    assert pick([], 3) == []


def test_the_input_is_not_changed() -> None:
    """The caller's list stays as it was."""
    found = _some("watch", 6) + _some("waiting", 6)
    before = list(found)
    pick(found, 1)
    assert found == before


@settings(max_examples=100, deadline=None)
@given(
    counts=st.lists(st.integers(0, 14), min_size=8, max_size=8),
    turn=st.integers(0, 50),
)
def test_any_mix_is_bounded_and_without_repeats(counts: list[int], turn: int) -> None:
    """The result has no repeats, only given candidates, and at most 20."""
    found = [
        one
        for rule, count in zip(candidates.RULES, counts, strict=True)
        for one in _some(rule, count)
    ]
    chosen = pick(found, turn)
    assert len({one.rel for one in chosen}) == len(chosen) <= candidates.MAX_CANDIDATES
    assert set(chosen) <= set(found)
    assert bool(chosen) == bool(found)


@settings(max_examples=100, deadline=None)
@given(rule=st.sampled_from(candidates.RULES), count=st.integers(1, 30), start=st.integers(0, 50))
def test_every_candidate_gets_its_turn(rule: str, count: int, start: int) -> None:
    """Over as many runs as a rule has pages, each of its candidates comes up once."""
    found = _some(rule, count)
    runs = range(start, start + math.ceil(count / candidates.PER_RULE))
    seen = [one for turn in runs for one in pick(found, turn)]
    assert sorted(seen, key=lambda one: one.rel) == found
