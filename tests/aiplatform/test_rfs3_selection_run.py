"""Tests for the selection run module (spec 8.2, 8.6, 8.8, 8.9)."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from aiplatform.inference.families import Family
from aiplatform.inference.selector.bench import Card, StubBench
from aiplatform.inference.selector.candidates import Candidate, SourcePolicy
from aiplatform.inference.selector.plan import SelectorSettings, record, select
from aiplatform.inference.selector.run import RunInput, run_selection
from aiplatform.inference.selector.store import save_cards

# ── helpers ──────────────────────────────────────────────────────────────


def _make_candidate(name: str, **kw: Any) -> Candidate:
    """Create a minimal valid candidate."""
    defaults: dict[str, Any] = dict(
        name=name,
        repo=f"org/{name}",
        revision="abc123",
        quant="4bit",
        family_of_origin="test",
        license="apache-2.0",
        size_gb=1.0,
        kv_bytes_per_token=20_000,
        files={"tokenizer_config.json": "t1", "chat_template.jinja": "c1"},
        fmt="mlx-safetensors",
    )
    defaults.update(kw)
    return Candidate(**defaults)  # type: ignore[arg-type]


def _make_policy() -> SourcePolicy:
    return SourcePolicy(
        publishers=frozenset({"org"}),
        licenses=frozenset({"apache-2.0"}),
    )


def _make_settings() -> SelectorSettings:
    return SelectorSettings()


def _now() -> datetime:
    return datetime(2025, 1, 1, tzinfo=UTC)


def _make_run_input(
    candidates: tuple[Candidate, ...],
    vendor_files: dict[str, dict[str, str]] | None = None,
    families: tuple[Family, ...] | None = None,
) -> RunInput:
    if vendor_files is None:
        vendor_files = {
            c.name: {"tokenizer_config.json": "t1", "chat_template.jinja": "c1"} for c in candidates
        }
    if families is None:
        families = (Family.CONVERSE, Family.REASON)
    return RunInput(
        candidates=candidates,
        policy=_make_policy(),
        vendor_files=vendor_files,
        families=families,
        settings=_make_settings(),
    )


def _make_card(candidate: str, family: Family, score: float) -> Card:
    return Card(candidate, family, score, decode_tps=50.0)


# ── test: complete run writes both files and plan matches ────────────────


def test_complete_run(tmp_path: Path) -> None:
    """A complete run writes both files, and the report's plan equals record(select(...))."""
    c1 = _make_candidate("alpha")
    c2 = _make_candidate("beta")
    candidates = (c1, c2)
    families = (Family.CONVERSE, Family.REASON)

    cards_map: dict[tuple[str, Family], Card] = {
        ("alpha", Family.CONVERSE): _make_card("alpha", Family.CONVERSE, 0.9),
        ("alpha", Family.REASON): _make_card("alpha", Family.REASON, 0.8),
        ("beta", Family.CONVERSE): _make_card("beta", Family.CONVERSE, 0.7),
        ("beta", Family.REASON): _make_card("beta", Family.REASON, 0.6),
    }
    bench = StubBench(cards_map)

    given = _make_run_input(candidates, families=families)
    now_val = _now()
    report = run_selection(given, bench, tmp_path, lambda: now_val, lambda: False)

    # Both files exist
    assert (tmp_path / "selection.json").exists()
    assert (tmp_path / "cards.json").exists()

    # Report keys
    assert report["version"] == 1
    assert report["complete"] is True
    assert report["started"] == now_val.isoformat()
    assert report["finished"] == now_val.isoformat()
    assert report["refused"] == {}
    assert report["plan"] is not None

    # Plan matches record(select(...))
    catalog = {c.name: c for c in candidates}
    all_cards = [cards_map[k] for k in sorted(cards_map)]
    expected_plan = record(select(all_cards, catalog, given.settings))
    assert report["plan"] == expected_plan

    # No models.lock
    assert not (tmp_path / "models.lock").exists()

    # Read back from disk to verify
    with open(tmp_path / "selection.json") as f:
        disk_report = json.load(f)
    assert disk_report == report


# ── test: refused candidate is listed and never measured ─────────────────


def test_refused_candidate(tmp_path: Path) -> None:
    """A refused candidate is listed with its problems and never measured."""
    c1 = _make_candidate("good", license="apache-2.0")
    c2 = _make_candidate("bad", license="proprietary")  # bad license
    candidates = (c1, c2)
    families = (Family.CONVERSE,)

    cards_map: dict[tuple[str, Family], Card] = {
        ("good", Family.CONVERSE): _make_card("good", Family.CONVERSE, 0.9),
    }
    bench = StubBench(cards_map)

    given = _make_run_input(candidates, families=families)
    report = run_selection(given, bench, tmp_path, _now, lambda: False)

    assert report["complete"] is True
    assert "bad" in report["refused"]
    assert len(report["refused"]["bad"]) > 0
    assert report["measured"] == [["good", "CONVERSE", 0.9]]


# ── test: candidate with no vendor entry is refused ─────────────────────


def test_candidate_no_vendor_entry(tmp_path: Path) -> None:
    """A candidate with no template files and no vendor entry is refused."""
    c1 = _make_candidate("with_vendor")
    c2 = _make_candidate("no_vendor")
    candidates = (c1, c2)
    families = (Family.CONVERSE,)

    # Only c1 has vendor files
    vendor_files = {"with_vendor": {"tokenizer_config.json": "t1", "chat_template.jinja": "c1"}}

    cards_map: dict[tuple[str, Family], Card] = {
        ("with_vendor", Family.CONVERSE): _make_card("with_vendor", Family.CONVERSE, 0.9),
    }
    bench = StubBench(cards_map)

    given = _make_run_input(candidates, vendor_files=vendor_files, families=families)
    report = run_selection(given, bench, tmp_path, _now, lambda: False)

    assert report["complete"] is True
    assert "no_vendor" in report["refused"]
    assert "no vendor files to compare with" in report["refused"]["no_vendor"]
    assert report["measured"] == [["with_vendor", "CONVERSE", 0.9]]


# ── test: stop after two cards ──────────────────────────────────────────


def test_stop_after_two_cards(tmp_path: Path) -> None:
    """stop after two cards: complete False, plan None, two cards saved."""
    c1 = _make_candidate("c1")
    c2 = _make_candidate("c2")
    candidates = (c1, c2)
    families = (Family.CONVERSE, Family.REASON, Family.CODE)

    cards_map: dict[tuple[str, Family], Card] = {
        ("c1", Family.CONVERSE): _make_card("c1", Family.CONVERSE, 0.9),
        ("c1", Family.REASON): _make_card("c1", Family.REASON, 0.8),
        ("c2", Family.CONVERSE): _make_card("c2", Family.CONVERSE, 0.7),
        ("c2", Family.REASON): _make_card("c2", Family.REASON, 0.6),
        ("c2", Family.CODE): _make_card("c2", Family.CODE, 0.5),
    }
    bench = StubBench(cards_map)

    call_count = 0

    def stop() -> bool:
        nonlocal call_count
        call_count += 1
        # After the second measure call, stop
        return call_count > 2

    given = _make_run_input(candidates, families=families)
    report = run_selection(given, bench, tmp_path, _now, stop)

    assert report["complete"] is False
    assert report["plan"] is None
    assert len(report["measured"]) == 2
    assert len(report["refused"]) == 0

    # Two cards saved on disk
    with open(tmp_path / "cards.json") as f:
        cards_data = json.load(f)
    assert len(cards_data["cards"]) == 2

    # No models.lock
    assert not (tmp_path / "models.lock").exists()


# ── test: bench raises on third card ────────────────────────────────────


def test_bench_raises_on_third_card(tmp_path: Path) -> None:
    """A bench that raises on the third card leaves two saved cards and no new report;
    an older report stays.
    """
    c1 = _make_candidate("c1")
    c2 = _make_candidate("c2")
    candidates = (c1, c2)
    families = (Family.CONVERSE, Family.REASON, Family.CODE)

    cards_map: dict[tuple[str, Family], Card] = {
        ("c1", Family.CONVERSE): _make_card("c1", Family.CONVERSE, 0.9),
        ("c1", Family.REASON): _make_card("c1", Family.REASON, 0.8),
        ("c2", Family.CONVERSE): _make_card("c2", Family.CONVERSE, 0.7),
        ("c2", Family.REASON): _make_card("c2", Family.REASON, 0.6),
        ("c2", Family.CODE): _make_card("c2", Family.CODE, 0.5),
    }

    call_count = 0

    class RaisingBench:
        def measure(self, candidate: Candidate, family: Family) -> Card | None:
            nonlocal call_count
            call_count += 1
            if call_count == 3:
                raise RuntimeError("bench failure")
            return cards_map.get((candidate.name, family))

    bench = RaisingBench()

    given = _make_run_input(candidates, families=families)

    # Write an older report first
    old_report = {
        "complete": True,
        "finished": _now().isoformat(),
        "measured": [],
        "plan": None,
        "refused": {},
        "started": _now().isoformat(),
        "version": 1,
    }
    save_cards(tmp_path / "cards.json", [], "2025-01-01T00:00:00+00:00")
    with open(tmp_path / "selection.json", "w") as f:
        json.dump(old_report, f, sort_keys=True)

    with pytest.raises(RuntimeError, match="bench failure"):
        run_selection(given, bench, tmp_path, _now, lambda: False)

    # Cards saved so far (2 cards before the third call)
    with open(tmp_path / "cards.json") as f:
        cards_data = json.load(f)
    assert len(cards_data["cards"]) == 2

    # Older report still exists (not overwritten)
    with open(tmp_path / "selection.json") as f:
        disk_report = json.load(f)
    assert disk_report == old_report

    # No models.lock
    assert not (tmp_path / "models.lock").exists()


# ── test: no models.lock and duplicate names refused ────────────────────


def test_no_models_lock_and_duplicate_names(tmp_path: Path) -> None:
    """No file named models.lock appears in the folder. Repeated names are refused."""
    c1 = _make_candidate("alpha")
    c2 = _make_candidate("beta")
    c3 = _make_candidate("alpha")  # duplicate name

    # First: verify no models.lock in a normal run
    candidates_ok = (c1, c2)
    given_ok = _make_run_input(candidates_ok)
    bench_ok = StubBench({})
    run_selection(given_ok, bench_ok, tmp_path, _now, lambda: False)
    assert not (tmp_path / "models.lock").exists()

    # Second: duplicate names raise ValueError
    candidates_dup = (c1, c3)
    given_dup = _make_run_input(candidates_dup)
    with pytest.raises(ValueError, match="duplicate"):
        run_selection(given_dup, bench_ok, tmp_path, _now, lambda: False)


# ── test: save after every card ──────────────────────────────────────────


def test_save_after_every_card(tmp_path: Path) -> None:
    """Cards are saved after each successful measure, so a killed run keeps work."""
    c1 = _make_candidate("c1")
    c2 = _make_candidate("c2")
    candidates = (c1, c2)
    families = (Family.CONVERSE, Family.REASON)

    cards_map: dict[tuple[str, Family], Card] = {
        ("c1", Family.CONVERSE): _make_card("c1", Family.CONVERSE, 0.9),
        ("c1", Family.REASON): _make_card("c1", Family.REASON, 0.8),
        ("c2", Family.CONVERSE): _make_card("c2", Family.CONVERSE, 0.7),
        ("c2", Family.REASON): _make_card("c2", Family.REASON, 0.6),
    }

    call_count = 0

    class SavingCheckBench:
        """Bench that verifies cards.json after each measure call."""

        def measure(self, candidate: Candidate, family: Family) -> Card | None:
            nonlocal call_count
            call_count += 1
            # On the second and third call, verify cards.json has the right count
            if call_count in (2, 3):
                with open(tmp_path / "cards.json") as f:
                    data = json.load(f)
                expected = call_count - 1  # call 2 -> 1 card, call 3 -> 2 cards
                assert len(data["cards"]) == expected, (
                    f"call {call_count}: expected {expected} cards, got {len(data['cards'])}"
                )
            return cards_map.get((candidate.name, family))

    bench = SavingCheckBench()
    given = _make_run_input(candidates, families=families)
    report = run_selection(given, bench, tmp_path, _now, lambda: False)

    assert report["complete"] is True
    assert len(report["measured"]) == 4


# ── test: KeyboardInterrupt leaves saved cards ───────────────────────────


def test_keyboard_interrupt_leaves_saved_cards(tmp_path: Path) -> None:
    """A KeyboardInterrupt from the bench leaves the cards saved so far."""
    c1 = _make_candidate("c1")
    c2 = _make_candidate("c2")
    candidates = (c1, c2)
    families = (Family.CONVERSE, Family.REASON, Family.CODE)

    cards_map: dict[tuple[str, Family], Card] = {
        ("c1", Family.CONVERSE): _make_card("c1", Family.CONVERSE, 0.9),
        ("c1", Family.REASON): _make_card("c1", Family.REASON, 0.8),
        ("c2", Family.CONVERSE): _make_card("c2", Family.CONVERSE, 0.7),
        ("c2", Family.REASON): _make_card("c2", Family.REASON, 0.6),
        ("c2", Family.CODE): _make_card("c2", Family.CODE, 0.5),
    }

    call_count = 0

    class KeyboardInterruptBench:
        def measure(self, candidate: Candidate, family: Family) -> Card | None:
            nonlocal call_count
            call_count += 1
            if call_count == 3:
                raise KeyboardInterrupt("user interrupted")
            return cards_map.get((candidate.name, family))

    bench = KeyboardInterruptBench()
    given = _make_run_input(candidates, families=families)

    with pytest.raises(KeyboardInterrupt, match="user interrupted"):
        run_selection(given, bench, tmp_path, _now, lambda: False)

    # Two cards saved before the KeyboardInterrupt
    with open(tmp_path / "cards.json") as f:
        cards_data = json.load(f)
    assert len(cards_data["cards"]) == 2
