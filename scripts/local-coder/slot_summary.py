"""Summarize a measured interval into an offline worker report.

Pure computation: no I/O, no side effects, no live loading.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

import slot_coverage
import slot_evidence
import slot_metrics
import slot_mix
import slot_windows


@dataclass(frozen=True)
class Summary:
    """Immutable report for a single measurement interval."""

    n: int
    start: datetime
    end: datetime
    comparable: bool
    completed: int
    accepted: int
    first: int
    hourly: float
    median: float | None
    proxy: float | None
    mix: dict[str, tuple[int, int]] | None
    memory: str
    chat: str


def _to_utc(dt: datetime) -> datetime:
    """Convert *dt* to UTC, raising ValueError if naive or invalid."""
    if not isinstance(dt, datetime):
        raise ValueError("dt must be a datetime instance")
    try:
        if dt.tzinfo is None or dt.utcoffset() is None:
            raise ValueError("must be timezone-aware")
        return dt.astimezone(UTC)
    except (TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("cannot convert dt to UTC") from exc
    except ValueError as exc:
        if str(exc) == "must be timezone-aware":
            raise
        raise ValueError("cannot convert dt to UTC") from exc


def summarize(  # noqa: PLR0913, PLR0917
    n: int,
    start: datetime,
    end: datetime,
    stable_since: datetime,
    attempts: Iterable[Mapping[str, object]],
    samples: Iterable[Mapping[str, object]],
    chats: Iterable[Mapping[str, object]],
    risks: Mapping[str, str],
) -> Summary:
    """Summarize a measured interval into a worker report.

    Args:
        n: Number of workers; must be a plain int in 1..8.
        start: Inclusive window start; must be timezone-aware.
        end: Exclusive window end; must be timezone-aware.
        stable_since: UTC instant when the count was verified stable.
        attempts: Iterable of attempt mappings.
        samples: Iterable of occupancy sample mappings.
        chats: Iterable of chat measurement mappings.
        risks: Mapping from task id to risk level.

    Returns:
        A frozen Summary with all computed fields.

    Raises:
        ValueError: If n is not a plain int in 1..8, or if any datetime
            is naive, or if stable_since > start, or if start >= end.
    """
    if type(n) is not int or not 1 <= n <= 8:
        raise ValueError("n must be a plain int in 1..8")

    start_utc = _to_utc(start)
    end_utc = _to_utc(end)
    stable_utc = _to_utc(stable_since)

    if stable_utc > start_utc:
        raise ValueError("stable_since must be <= start")
    if start_utc >= end_utc:
        raise ValueError("start must be earlier than end")

    wall_seconds = (end_utc - start_utc).total_seconds()

    attempt_list = list(slot_evidence.in_window(attempts, start_utc, end_utc))
    sample_list = list(slot_evidence.in_window(samples, start_utc, end_utc))
    chat_list = list(slot_evidence.in_window(chats, start_utc, end_utc))

    memory = slot_evidence.memory_signal(sample_list, attempt_list, swap_limit_mb=256.0)
    chat = slot_evidence.chat_signal(chat_list)

    completed, accepted, first, hourly, _ = slot_metrics.work_rates(attempt_list, wall_seconds)
    completed_stream, valid, median = slot_metrics.stream_rates(attempt_list)
    proxy = slot_metrics.aggregate_rate(attempt_list, n)
    mix = slot_mix.risk_mix(attempt_list, risks)

    comparable = (
        slot_windows.busy_window(sample_list, start_utc, end_utc, n, min_share=0.95)
        and slot_coverage.covers_attempts(attempt_list, stable_utc)
        and completed == completed_stream
        and completed == valid
        and mix is not None
        and proxy is not None
    )

    return Summary(
        n=n,
        start=start_utc,
        end=end_utc,
        comparable=comparable,
        completed=completed,
        accepted=accepted,
        first=first,
        hourly=hourly,
        median=median,
        proxy=proxy,
        mix=mix,
        memory=memory,
        chat=chat,
    )
