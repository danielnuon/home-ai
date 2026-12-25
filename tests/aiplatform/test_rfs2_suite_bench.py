"""Tests for SuiteBench: bench over an injected solver (spec 8.6, 25.4)."""

from collections.abc import Callable

import pytest

from aiplatform.inference.families import Family
from aiplatform.inference.selector.candidates import Candidate
from aiplatform.inference.selector.plan import (
    SelectorSettings,
    passes_gates,
    select,
)
from aiplatform.inference.selector.suite_bench import Speed, SuiteBench
from aiplatform.inference.selector.suites import Item

KV = 20 * 2048
TEMPLATES = {"tokenizer_config.json": "t1", "chat_template.jinja": "c1"}


def make_candidate(name: str = "test") -> Candidate:
    """A stand-in candidate."""
    return Candidate(
        name,
        f"qwen/{name}",
        "abc",
        "4bit",
        "qwen",
        "apache-2.0",
        5.0,
        KV,
        files=dict(TEMPLATES),
    )


def item_with_word(word: str) -> Item:
    """An item whose scorer checks for a word in the output."""
    return Item(
        f"item-{word}",
        f"Say something about {word}",
        lambda out: 1.0 if word in out else 0.0,
    )


class TestSuiteBenchPerfect:
    """A perfect solver scores 1.0 with the right seconds per item."""

    def test_perfect_solver(self) -> None:
        """Perfect solver produces score 1.0 and correct gpu_seconds_per_item."""
        items = [item_with_word("hello")]
        time_values = [0.0, 2.0]
        idx = [0]

        def clock() -> float:
            val = time_values[idx[0]]
            idx[0] += 1
            return val

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                return "hello world"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=50.0, prefill_tps=100.0, errors=0, effective_context=16384)

        bench = SuiteBench(
            suites={Family.CONVERSE: items},
            solver=solve_fn,
            speed=speed_fn,
            clock=clock,
            attempts=(1,),
        )
        candidate = make_candidate()
        card = bench.measure(candidate, Family.CONVERSE)
        assert card is not None
        assert card.score == 1.0
        assert card.errors == 0
        assert card.gpu_seconds_per_item == 2.0
        assert card.pass_at == {1: 1.0}


class TestSuiteBenchAttempt2:
    """One succeeds only on attempt 2: score 0.0, pass_at[1]==0.0, pass_at[3]==1.0."""

    def test_succeeds_on_attempt_2(self) -> None:
        """Solver succeeds only on attempt 2 (index 1)."""
        items = [item_with_word("hello")]

        def clock() -> float:
            return 0.0

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                if n == 1:
                    return "hello world"
                return "other"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=50.0, prefill_tps=100.0, errors=0, effective_context=16384)

        bench = SuiteBench(
            suites={Family.CONVERSE: items},
            solver=solve_fn,
            speed=speed_fn,
            clock=clock,
            attempts=(1, 3),
        )
        candidate = make_candidate()
        card = bench.measure(candidate, Family.CONVERSE)
        assert card is not None
        assert card.score == 0.0
        assert card.pass_at[1] == 0.0
        assert card.pass_at[3] == 1.0


class TestSuiteBenchSlowAndErrors:
    """A slow candidate and one with errors get score 0.0 and the solver is never called."""

    def test_slow_candidate(self) -> None:
        """Decode speed below minimum means score 0.0 and solver not called."""
        items = [item_with_word("hello")]
        solver_called = False

        def clock() -> float:
            return 0.0

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                nonlocal solver_called
                solver_called = True
                return "hello world"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=10.0, prefill_tps=100.0, errors=0, effective_context=16384)

        bench = SuiteBench(
            suites={Family.CONVERSE: items},
            solver=solve_fn,
            speed=speed_fn,
            clock=clock,
            attempts=(1,),
        )
        candidate = make_candidate()
        card = bench.measure(candidate, Family.CONVERSE)
        assert card is not None
        assert card.score == 0.0
        assert card.errors == 0
        assert not solver_called

    def test_errors_candidate(self) -> None:
        """Errors > 0 means score 0.0 and solver not called."""
        items = [item_with_word("hello")]
        solver_called = False

        def clock() -> float:
            return 0.0

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                nonlocal solver_called
                solver_called = True
                return "hello world"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=50.0, prefill_tps=100.0, errors=2, effective_context=16384)

        bench = SuiteBench(
            suites={Family.CONVERSE: items},
            solver=solve_fn,
            speed=speed_fn,
            clock=clock,
            attempts=(1,),
        )
        candidate = make_candidate()
        card = bench.measure(candidate, Family.CONVERSE)
        assert card is not None
        assert card.score == 0.0
        assert card.errors == 2
        assert not solver_called


class TestSuiteBenchSolverRaises:
    """A solver that raises once gives a card with errors == 1."""

    def test_solver_raises_once(self) -> None:
        """Solver raises once; card has errors == 1."""
        items = [item_with_word("hello")]
        raise_count = 0

        def clock() -> float:
            return 0.0

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                nonlocal raise_count
                if raise_count == 0:
                    raise_count += 1
                    raise RuntimeError("boom")
                return "hello world"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=50.0, prefill_tps=100.0, errors=0, effective_context=16384)

        bench = SuiteBench(
            suites={Family.CONVERSE: items},
            solver=solve_fn,
            speed=speed_fn,
            clock=clock,
            attempts=(1,),
        )
        candidate = make_candidate()
        card = bench.measure(candidate, Family.CONVERSE)
        assert card is not None
        assert card.errors == 1

    def test_solver_raises_refused_by_gates(self) -> None:
        """Card with errors == 1 is refused by plan.passes_gates."""
        items = [item_with_word("hello")]
        raise_count = 0

        def clock() -> float:
            return 0.0

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                nonlocal raise_count
                if raise_count == 0:
                    raise_count += 1
                    raise RuntimeError("boom")
                return "hello world"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=50.0, prefill_tps=100.0, errors=0, effective_context=16384)

        bench = SuiteBench(
            suites={Family.CONVERSE: items},
            solver=solve_fn,
            speed=speed_fn,
            clock=clock,
            attempts=(1,),
        )
        candidate = make_candidate()
        card = bench.measure(candidate, Family.CONVERSE)
        assert card is not None
        assert card.errors == 1
        assert not passes_gates(card, candidate)


class TestSuiteBenchNoSuite:
    """No suite gives None."""

    def test_no_suite(self) -> None:
        """No suite for family returns None."""
        items = [item_with_word("hello")]

        def clock() -> float:
            return 0.0

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                return "hello"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=50.0, prefill_tps=100.0, errors=0, effective_context=16384)

        bench = SuiteBench(
            suites={Family.CONVERSE: items},
            solver=solve_fn,
            speed=speed_fn,
            clock=clock,
            attempts=(1,),
        )
        candidate = make_candidate()
        card = bench.measure(candidate, Family.REASON)
        assert card is None


class TestSuiteBenchConstructor:
    """Each bad constructor argument is refused."""

    def test_empty_suites(self) -> None:
        """Empty suites dict is allowed."""
        bench = SuiteBench(
            suites={},
            solver=lambda c, f: lambda i, n: "",
            speed=lambda c, f: Speed(50.0, 100.0, 0, 16384),
            clock=lambda: 0.0,
        )
        assert bench is not None

    def test_duplicate_item_ids(self) -> None:
        """Duplicate item ids across suites raises ValueError."""
        item = item_with_word("hello")
        with pytest.raises(ValueError, match="duplicate item id"):
            SuiteBench(
                suites={Family.CONVERSE: [item, item]},
                solver=lambda c, f: lambda i, n: "",
                speed=lambda c, f: Speed(50.0, 100.0, 0, 16384),
                clock=lambda: 0.0,
            )

    def test_attempts_below_one(self) -> None:
        """Attempts below 1 raises ValueError."""
        with pytest.raises(ValueError, match="attempts must be at least 1"):
            SuiteBench(
                suites={Family.CONVERSE: [item_with_word("hello")]},
                solver=lambda c, f: lambda i, n: "",
                speed=lambda c, f: Speed(50.0, 100.0, 0, 16384),
                clock=lambda: 0.0,
                attempts=(0,),
            )


class TestSuiteBenchSelect:
    """select accepts the cards of a run over all families."""

    def test_select_accepts_cards(self) -> None:
        """Cards from SuiteBench are accepted by select."""
        items_conv = [item_with_word("hello")]
        items_reason = [item_with_word("reason")]
        items_code = [item_with_word("code")]
        items_review = [item_with_word("review")]
        items_extract = [item_with_word("extract")]
        items_write = [item_with_word("write")]
        items_embed = [item_with_word("embed")]

        def clock() -> float:
            return 0.0

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                return f"answer for {family}"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(
                decode_tps=50.0,
                prefill_tps=100.0,
                errors=0,
                effective_context=16384,
            )

        bench = SuiteBench(
            suites={
                Family.CONVERSE: items_conv,
                Family.REASON: items_reason,
                Family.CODE: items_code,
                Family.REVIEW: items_review,
                Family.EXTRACT: items_extract,
                Family.WRITE: items_write,
                Family.EMBED: items_embed,
            },
            solver=solve_fn,
            speed=speed_fn,
            clock=clock,
            attempts=(1,),
        )
        candidate = make_candidate()
        cards = [
            bench.measure(candidate, Family.CONVERSE),
            bench.measure(candidate, Family.REASON),
            bench.measure(candidate, Family.CODE),
            bench.measure(candidate, Family.REVIEW),
            bench.measure(candidate, Family.EXTRACT),
            bench.measure(candidate, Family.WRITE),
            bench.measure(candidate, Family.EMBED),
        ]
        cards = [c for c in cards if c is not None]
        catalog = {candidate.name: candidate}
        settings = SelectorSettings()
        plan = select(cards, catalog, settings)
        assert plan is not None
        assert plan.lock is not None


class TestSuiteBenchValidation:
    """Tests for constructor validation (findings from review)."""

    def test_empty_mapping_is_allowed(self) -> None:
        """An empty mapping {} should be accepted by the constructor."""
        time_values = [0.0, 1.0]
        idx = [0]

        def clock() -> float:
            val = time_values[idx[0]]
            idx[0] += 1
            return val

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                return "hello world"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=50.0, prefill_tps=100.0, errors=0, effective_context=16384)

        # Empty mapping should be allowed
        bench = SuiteBench(
            suites={},
            solver=solve_fn,
            speed=speed_fn,
            clock=clock,
            attempts=(1,),
        )
        candidate = make_candidate()
        card = bench.measure(candidate, Family.CONVERSE)
        assert card is None

    def test_empty_suite_list_is_refused(self) -> None:
        """A family with an empty list [] should raise ValueError."""
        time_values = [0.0, 1.0]
        idx = [0]

        def clock() -> float:
            val = time_values[idx[0]]
            idx[0] += 1
            return val

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                return "hello world"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=50.0, prefill_tps=100.0, errors=0, effective_context=16384)

        with pytest.raises(ValueError, match="empty"):
            SuiteBench(
                suites={Family.CONVERSE: []},
                solver=solve_fn,
                speed=speed_fn,
                clock=clock,
                attempts=(1,),
            )

    def test_same_list_used_for_two_families(self) -> None:
        """The same list object used for two families should be allowed."""
        items = [item_with_word("hello")]

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                return "hello world"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=50.0, prefill_tps=100.0, errors=0, effective_context=16384)

        # Same list object for two families should be allowed
        bench = SuiteBench(
            suites={
                Family.CONVERSE: items,
                Family.REASON: items,
            },
            solver=solve_fn,
            speed=speed_fn,
            clock=lambda: 0.0,
            attempts=(1,),
        )
        assert bench is not None

    def test_duplicate_ids_across_families_is_allowed(self) -> None:
        """The same item id used in two different families should be allowed."""
        item1 = item_with_word("hello")
        item2 = item_with_word("world")

        time_values = [0.0, 1.0]
        idx = [0]

        def clock() -> float:
            val = time_values[idx[0]]
            idx[0] += 1
            return val

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                return "hello world"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=50.0, prefill_tps=100.0, errors=0, effective_context=16384)

        # Same id in two families should be allowed
        bench = SuiteBench(
            suites={
                Family.CONVERSE: [item1],
                Family.REASON: [item2],
            },
            solver=solve_fn,
            speed=speed_fn,
            clock=clock,
            attempts=(1,),
        )
        assert bench is not None

    def test_duplicate_ids_within_same_list_is_refused(self) -> None:
        """The same item id appearing twice in one family's list should raise ValueError."""
        item1 = item_with_word("hello")

        time_values = [0.0, 1.0]
        idx = [0]

        def clock() -> float:
            val = time_values[idx[0]]
            idx[0] += 1
            return val

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                return "hello world"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=50.0, prefill_tps=100.0, errors=0, effective_context=16384)

        with pytest.raises(ValueError, match="duplicate"):
            SuiteBench(
                suites={Family.CONVERSE: [item1, item1]},
                solver=solve_fn,
                speed=speed_fn,
                clock=clock,
                attempts=(1,),
            )

    def test_empty_attempts_tuple_is_refused(self) -> None:
        """An empty attempts tuple () should raise ValueError."""
        time_values = [0.0, 1.0]
        idx = [0]

        def clock() -> float:
            val = time_values[idx[0]]
            idx[0] += 1
            return val

        def solve_fn(candidate: Candidate, family: Family) -> Callable[[Item, int], str]:
            def solver(item: Item, n: int) -> str:
                return "hello world"

            return solver

        def speed_fn(candidate: Candidate, family: Family) -> Speed:
            return Speed(decode_tps=50.0, prefill_tps=100.0, errors=0, effective_context=16384)

        with pytest.raises(ValueError, match="attempts"):
            SuiteBench(
                suites={Family.CONVERSE: [item_with_word("hello")]},
                solver=solve_fn,
                speed=speed_fn,
                clock=clock,
                attempts=(),
            )
