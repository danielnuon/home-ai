"""Aggregate local token usage from synthetic shim lines."""

from collections.abc import Iterable
from pathlib import Path
from typing import Any, cast

from bench_parallel import parse_shim_line


def local_usage(lines: Iterable[str]) -> dict[str, int | None]:
    """Sum token usage from shim call lines.

    Consumes a one-shot stream of synthetic shim lines, ignoring unrelated
    lines and handling ValueError from excessive digits without copying
    any input.  Counts every valid worker call including retries.

    Args:
        lines: An iterable of shim output lines.

    Returns:
        A dict with keys ``calls``, ``tokens_in``, ``cached_tokens``,
        ``tokens_out``, ``prefill_ms``, ``decode_ms`` and ``max_streams``.
        When no valid line is found, ``calls`` is
        ``0`` and the other six
        values are ``None``.

    Raises:
        ValueError: When a line contains excessive digits that overflow
            during ``int()`` conversion.
    """
    calls = 0
    tokens_in: int | None = None
    cached_tokens: int | None = None
    tokens_out: int | None = None
    prefill_ms: int | None = None
    decode_ms: int | None = None
    max_streams: int | None = None

    for line in lines:
        record = parse_shim_line(line)
        if record is None:
            continue
        calls += 1
        prompt = record["prompt"]
        cached = record["cached"]
        think = record["think"]
        answer = record["answer"]
        pre, dec, streams = record["prefill_ms"], record["decode_ms"], record["streams"]
        prefill_ms = pre if prefill_ms is None else prefill_ms + pre
        decode_ms = dec if decode_ms is None else decode_ms + dec
        max_streams = streams if max_streams is None else max(max_streams, streams)
        if tokens_in is None:
            tokens_in = prompt
            cached_tokens = cached
            tokens_out = think + answer
        else:
            tokens_in += prompt
            cached_tokens += cached
            tokens_out += think + answer

    if calls == 0:
        return {
            "calls": 0,
            "tokens_in": None,
            "cached_tokens": None,
            "tokens_out": None,
            "prefill_ms": None,
            "decode_ms": None,
            "max_streams": None,
        }

    return {
        "calls": calls,
        "tokens_in": tokens_in,
        "cached_tokens": cached_tokens,
        "tokens_out": tokens_out,
        "prefill_ms": prefill_ms,
        "decode_ms": decode_ms,
        "max_streams": max_streams,
    }


def usage_for_run(log_path: Path) -> dict[str, int | None]:
    """Attach safe totals from the isolated model record to a run result.

    Opens only the provided attempt log in read-only binary mode, reading
    at most 4_000_001 bytes.  Decodes as UTF-8 with errors replaced and
    feeds the lines to ``local_usage``.  On ``OSError``, when the file
    exceeds 4_000_000 bytes, or when ``local_usage`` raises ``ValueError``,
    returns ``local_usage(())`` without a partial count.  Does not log,
    propagate, or return any raw strings.  This function never raises.

    Args:
        log_path: Path to the synthetic shim log file.

    Returns:
        A dict with keys ``calls``, ``tokens_in``, ``cached_tokens``,
        and ``tokens_out`` from ``local_usage``.
    """
    try:
        with open(log_path, "rb") as fh:
            data = fh.read(4_000_001)
    except OSError:
        return local_usage(())

    if len(data) > 4_000_000:
        return local_usage(())

    text = data.decode("utf-8", errors="replace")
    lines = text.splitlines()
    try:
        return local_usage(lines)
    except ValueError:
        return local_usage(())


def latest_speed(log_path: Path) -> float | None:
    """Return the speed of the newest parsed call line, or None.

    Reads at most the last 65_536 bytes of the file (seek from the end;
    read-only, binary, decoded as UTF-8 with errors replaced), takes the
    last line for which ``parse_shim_line`` returns a record, and returns
    ``(think + answer) / (decode_ms / 1000)`` rounded to one decimal place.

    Returns None when the file is missing or unreadable, no line parses,
    the newest parsed line has no tokens or a decode time of zero or less,
    or the result is not between 0 and 1000.  A ``ValueError`` from
    ``parse_shim_line`` counts as a line that does not parse.
    The function never raises.
    """
    try:
        with open(log_path, "rb") as fh:
            fh.seek(0, 2)
            file_size = fh.tell()
            if file_size <= 65_536:
                fh.seek(0)
                data = fh.read()
                start = 0
            else:
                fh.seek(-65_536, 2)
                data = fh.read(65_536)
                start = file_size - 65_536
    except OSError:
        return None

    if not data:
        return None

    text = data.decode("utf-8", errors="replace")
    lines = text.splitlines()

    # If the read started in the middle of the file, drop the first
    # possibly cut line.
    if start > 0:
        lines = lines[1:]

    last_record = _find_last_record(lines)
    if last_record is None:
        return None

    return _compute_speed(last_record)


def _find_last_record(lines: list[str]) -> dict[str, Any] | None:
    """Find the last parseable shim call record in *lines*."""
    last = None
    for line in lines:
        try:
            record = parse_shim_line(line)
        except ValueError:
            continue
        if record is not None:
            last = record
    return last


def _compute_speed(record: dict[str, Any]) -> float | None:
    """Compute speed from a parsed record, or None if invalid."""
    think = record["think"]
    answer = record["answer"]
    decode_ms = record["decode_ms"]

    total_tokens = think + answer
    if total_tokens == 0:
        return None
    if decode_ms <= 0:
        return None

    think_f = cast(float, think)
    answer_f = cast(float, answer)
    speed = think_f + answer_f
    speed = speed / (cast(float, decode_ms) / 1000)
    speed = round(speed, 1)

    if speed < 0 or speed > 1000:
        return None

    return speed
