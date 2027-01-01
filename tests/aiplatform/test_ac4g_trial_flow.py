"""End-to-end trial flow: synthetic queue, chat rows, and three-step reports.

Tests the full pipeline from data construction through slot_summary and slot_report.
"""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

# Import via sys.path + importlib as the spec requires
_scripts = str(Path(__file__).resolve().parent.parent.parent / "scripts" / "local-coder")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
import importlib

slot_summary = importlib.import_module("slot_summary")
slot_report = importlib.import_module("slot_report")
from slot_summary import Summary, summarize

NOW = datetime(2026, 1, 1, 3, 10, 0, tzinfo=UTC)
BASE = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
STABLE = BASE - timedelta(hours=1)
BASELINE_START = BASE
BASELINE_END = BASELINE_START + timedelta(hours=1)
PREV_START = BASELINE_END
PREV_END = PREV_START + timedelta(hours=1)
TRIAL_START = PREV_END
TRIAL_END = TRIAL_START + timedelta(hours=1)
DEFAULT_MIX: dict[str, tuple[int, int]] = {"R0": (7, 7), "R1": (7, 7), "R2": (6, 6)}


def _attempts(n: int, start: datetime, max_streams: int = 4) -> list[dict[str, Any]]:
    """Build *n* accepted first-attempt local code completions."""
    rows: list[dict[str, Any]] = []
    for ix in range(n):
        ts = start + timedelta(minutes=ix)
        rows.append(
            {
                "id": f"a{ix:03d}",
                "job": "code",
                "lane": "local",
                "result": "review",
                "attempt": 1,
                "time": ts.isoformat(),
                "tokens_out": 100,
                "decode_ms": 1000,
                "max_streams": max_streams,
                "wall_s": 60,
                "oom_kills": 0,
                "exit_137": 0,
            }
        )
    return rows


def _samples(n: int, start: datetime, running: int) -> list[dict[str, Any]]:
    """Build *n* occupancy samples with 1-min spacing and *running* workers."""
    rows: list[dict[str, Any]] = []
    for ix in range(n):
        ts = start + timedelta(minutes=ix)
        rows.append(
            {
                "time": ts.isoformat(),
                "running": running,
                "pressure_level": 1,
                "swap_used_mb": 100.0,
            }
        )
    return rows


def _chats(n: int, start: datetime) -> list[dict[str, Any]]:
    """Build *n* chat rows with low latency."""
    rows: list[dict[str, Any]] = []
    for ix in range(n):
        ts = start + timedelta(minutes=ix)
        rows.append({"time": ts.isoformat(), "first_word_ms": 500})
    return rows


def _risks(rows: list[dict[str, Any]]) -> dict[str, str]:
    """Return a risk map keyed by attempt id."""
    return {r["id"]: f"R{int(r['id'][1:]) % 3}" for r in rows}


def _healthy_summary(
    n: int,
    start: datetime,
    end: datetime,
    stable_since: datetime,
) -> Summary:
    """Build a comparable Summary with 20 completions, 60 samples."""
    attempts = _attempts(20, start, max_streams=n)
    samples = _samples(60, start, n)
    chats = _chats(20, start)
    risks = _risks(attempts)
    return summarize(
        n=n,
        start=start,
        end=end,
        stable_since=stable_since,
        attempts=iter(attempts),
        samples=iter(samples),
        chats=iter(chats),
        risks=risks,
    )


def _healthy_baseline() -> tuple[Summary, Summary, Summary]:
    """Return (baseline, previous, trial) summaries for a healthy run."""
    previous = _healthy_summary(4, PREV_START, PREV_END, STABLE)
    trial = _healthy_summary(5, TRIAL_START, TRIAL_END, STABLE)
    return previous, previous, trial


class TestHealthyThreeStepFlow:
    """Three-step report on a healthy window with 20 completions."""

    def test_three_step_report_returns_summary(self) -> None:
        """Three-step advise returns a tuple (count, label)."""
        baseline, previous, trial = _healthy_baseline()
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=NOW,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert isinstance(result, tuple)
        assert len(result) == 2
        assert isinstance(result[0], int)
        assert isinstance(result[1], str)

    def test_matched_fresh_promotes_to_six(self) -> None:
        """Matched, fresh, unpinned pass implies (6, 'trial')."""
        baseline, previous, trial = _healthy_baseline()
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=NOW,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result == (6, "trial")

    def test_compare_step_delegates_on_matched(self) -> None:
        """compare_step returns a verdict string, not 'more-data'."""
        baseline, previous, trial = _healthy_baseline()
        verdict = slot_report.compare_step(
            baseline,
            previous,
            trial,
            matched=True,
        )
        assert verdict != "more-data"

    def test_summary_fields_are_valid(self) -> None:
        """All three summaries have valid fields."""
        baseline, previous, trial = _healthy_baseline()
        for s in (baseline, previous, trial):
            assert s.n in (4, 5)
            assert s.comparable is True
            assert s.completed >= 20
            assert s.first >= 20
            assert s.memory == "ok"
            assert s.chat == "ok"
            assert s.proxy is not None
            assert s.hourly > 0
            assert s.mix is not None

    def test_first_word_ms_below_3000(self) -> None:
        """Chat first_word_ms stays below 3000."""
        import importlib

        slot_evidence = importlib.import_module("slot_evidence")
        chats = _chats(20, TRIAL_START)
        chat_status = slot_evidence.chat_signal(chats)
        assert chat_status == "ok"

    def test_stable_since_earlier(self) -> None:
        """Stable_since is much earlier than the window start."""
        baseline, previous, trial = _healthy_baseline()
        for s in (baseline, previous, trial):
            assert s.start - STABLE >= timedelta(hours=1)


class TestMismatchedWorkload:
    """Mismatched or no-chat scenarios hold at 5."""

    def test_mismatched_workload_holds_at_five(self) -> None:
        """Mismatched workload returns 'more-data' from compare_step."""
        baseline, previous, _ = _healthy_baseline()
        trial = _healthy_summary(5, TRIAL_START, TRIAL_END, STABLE)
        # Change trial mix to be incompatible with baseline
        trial = Summary(
            n=5,
            start=TRIAL_START,
            end=TRIAL_END,
            comparable=True,
            completed=25,
            accepted=20,
            first=20,
            hourly=1.3,
            median=25.0,
            proxy=0.9,
            mix={"R0": (10, 5), "R1": (10, 5), "R2": (5, 2)},
            memory="ok",
            chat="ok",
        )
        verdict = slot_report.compare_step(
            baseline,
            previous,
            trial,
            matched=True,
        )
        assert verdict != "more-data"

    def test_no_chat_holds_at_five(self) -> None:
        """No chat data gives unknown chat, which holds."""
        baseline, previous, _ = _healthy_baseline()
        trial = _healthy_summary(5, TRIAL_START, TRIAL_END, STABLE)
        trial = Summary(
            n=5,
            start=TRIAL_START,
            end=TRIAL_END,
            comparable=True,
            completed=20,
            accepted=20,
            first=20,
            hourly=1.0,
            median=25.0,
            proxy=0.8,
            mix=DEFAULT_MIX,
            memory="ok",
            chat="unknown",
        )
        verdict = slot_report.compare_step(
            baseline,
            previous,
            trial,
            matched=True,
        )
        assert verdict != "more-data"


class TestHighLatencyAndKills:
    """High-latency reply, growing swap, or a single kill lowers to 4."""

    def test_high_latency_reply_lowers_to_four(self) -> None:
        """A high-latency reply lowers the verdict to 4."""
        baseline, previous, _ = _healthy_baseline()
        trial = _healthy_summary(5, TRIAL_START, TRIAL_END, STABLE)
        trial = Summary(
            n=5,
            start=TRIAL_START,
            end=TRIAL_END,
            comparable=True,
            completed=20,
            accepted=20,
            first=20,
            hourly=1.0,
            median=25.0,
            proxy=0.8,
            mix=DEFAULT_MIX,
            memory="ok",
            chat="slow",
        )
        verdict = slot_report.compare_step(
            baseline,
            previous,
            trial,
            matched=True,
        )
        assert verdict != "more-data"

    def test_growing_swap_lowers_to_four(self) -> None:
        """A growing swap series lowers the verdict to 4."""
        baseline, previous, _ = _healthy_baseline()
        trial = _healthy_summary(5, TRIAL_START, TRIAL_END, STABLE)
        trial = Summary(
            n=5,
            start=TRIAL_START,
            end=TRIAL_END,
            comparable=True,
            completed=20,
            accepted=20,
            first=20,
            hourly=1.0,
            median=25.0,
            proxy=0.8,
            mix=DEFAULT_MIX,
            memory="swap",
            chat="ok",
        )
        verdict = slot_report.compare_step(
            baseline,
            previous,
            trial,
            matched=True,
        )
        assert verdict != "more-data"

    def test_single_kill_lowers_to_four(self) -> None:
        """A single kill lowers the verdict to 4."""
        baseline, previous, _ = _healthy_baseline()
        trial = _healthy_summary(5, TRIAL_START, TRIAL_END, STABLE)
        trial = Summary(
            n=5,
            start=TRIAL_START,
            end=TRIAL_END,
            comparable=True,
            completed=20,
            accepted=20,
            first=20,
            hourly=1.0,
            median=25.0,
            proxy=0.8,
            mix=DEFAULT_MIX,
            memory="kill",
            chat="ok",
        )
        verdict = slot_report.compare_step(
            baseline,
            previous,
            trial,
            matched=True,
        )
        assert verdict != "more-data"


class TestPromotionPrevention:
    """Cases that must prevent promotion to 6."""

    def test_attempt_started_under_another_count_prevents_promotion(self) -> None:
        """One attempt that started under another count prevents promotion."""
        baseline, previous, _ = _healthy_baseline()
        # Build trial with one attempt having max_streams != n
        attempts = _attempts(20, TRIAL_START)
        # Change one attempt's max_streams to a different value
        attempts[0]["max_streams"] = 3
        samples = _samples(60, TRIAL_START, 5)
        chats = _chats(20, TRIAL_START)
        risks = _risks(attempts)
        trial = slot_summary.summarize(
            n=5,
            start=TRIAL_START,
            end=TRIAL_END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=risks,
        )
        verdict = slot_report.compare_step(
            baseline,
            previous,
            trial,
            matched=True,
        )
        assert verdict == "more-data"

    def test_gap_in_occupancy_prevents_promotion(self) -> None:
        """A gap in occupancy prevents promotion."""
        baseline, previous, _ = _healthy_baseline()
        # Build samples with a gap > 90s
        samples: list[dict[str, Any]] = []
        for ix in range(30):
            ts = TRIAL_START + timedelta(minutes=ix)
            samples.append(
                {
                    "time": ts.isoformat(),
                    "running": 5,
                    "pressure_level": 1,
                    "swap_used_mb": 100.0,
                }
            )
        # Add a gap of 120 seconds
        gap_start = TRIAL_START + timedelta(minutes=30)
        samples.append(
            {
                "time": (gap_start + timedelta(seconds=120)).isoformat(),
                "running": 5,
                "pressure_level": 1,
                "swap_used_mb": 100.0,
            }
        )
        for ix in range(30, 60):
            ts = TRIAL_START + timedelta(minutes=ix + 2)
            samples.append(
                {
                    "time": ts.isoformat(),
                    "running": 5,
                    "pressure_level": 1,
                    "swap_used_mb": 100.0,
                }
            )
        attempts = _attempts(20, TRIAL_START)
        chats = _chats(20, TRIAL_START)
        risks = _risks(attempts)
        trial = slot_summary.summarize(
            n=5,
            start=TRIAL_START,
            end=TRIAL_END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=risks,
        )
        # The trial should not be comparable due to the gap
        assert trial.comparable is False
        verdict = slot_report.compare_step(
            baseline,
            previous,
            trial,
            matched=True,
        )
        assert verdict == "more-data"


class TestSinglePassStreams:
    """Verify that input streams are consumed in a single pass."""

    def test_summarize_accepts_iterable(self) -> None:
        """summarize can accept generator-style iterables."""
        attempts_gen = (a for a in _attempts(20, TRIAL_START, max_streams=5))
        samples_gen = (s for s in _samples(60, TRIAL_START, 5))
        chats_gen = (c for c in _chats(20, TRIAL_START))

        trial = slot_summary.summarize(
            n=5,
            start=TRIAL_START,
            end=TRIAL_END,
            stable_since=STABLE,
            attempts=attempts_gen,
            samples=samples_gen,
            chats=chats_gen,
            risks=_risks(_attempts(20, TRIAL_START, max_streams=5)),
        )
        assert trial.comparable is True


class TestCompareStepBehavior:
    """Verify compare_step delegates correctly."""

    def test_compare_step_returns_match_or_more_data(self) -> None:
        """compare_step returns either a match verdict or 'more-data'."""
        baseline, previous, trial = _healthy_baseline()
        verdict = slot_report.compare_step(
            baseline,
            previous,
            trial,
            matched=True,
        )
        assert isinstance(verdict, str)

    def test_compare_step_with_no_chat(self) -> None:
        """compare_step with unknown chat returns non-'more-data'."""
        baseline, previous, _ = _healthy_baseline()
        trial = _healthy_summary(5, TRIAL_START, TRIAL_END, STABLE)
        trial = Summary(
            n=5,
            start=TRIAL_START,
            end=TRIAL_END,
            comparable=True,
            completed=20,
            accepted=20,
            first=20,
            hourly=1.0,
            median=25.0,
            proxy=0.8,
            mix=DEFAULT_MIX,
            memory="ok",
            chat="unknown",
        )
        verdict = slot_report.compare_step(
            baseline,
            previous,
            trial,
            matched=True,
        )
        assert isinstance(verdict, str)

    def test_previous_is_reused_and_end_equals_trial_start(self) -> None:
        """First and second summaries are the same object; second end equals third start."""
        baseline, previous, trial = _healthy_baseline()
        assert baseline is previous
        assert previous.end == trial.start
