"""Aggregate local token usage from synthetic shim lines."""

from collections.abc import Iterable
from pathlib import Path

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
        ``tokens_out``, ``prefill_ms``, ``decode_ms``, and ``max_streams``.
        When no valid line is found, ``calls`` is ``0`` and all numeric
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
        if tokens_in is None:
            tokens_in = prompt
            cached_tokens = cached
            tokens_out = think + answer
        else:
            tokens_in += prompt
            cached_tokens += cached
            tokens_out += think + answer

        pre, dec, streams = record["prefill_ms"], record["decode_ms"], record["streams"]
        prefill_ms = pre if prefill_ms is None else prefill_ms + pre
        decode_ms = dec if decode_ms is None else decode_ms + dec
        max_streams = streams if max_streams is None else max(max_streams, streams)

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
    """Read a log file and return local_usage results.

    Args:
        log_path: Path to the log file.

    Returns:
        A dict of usage totals from the log file.
    """
    try:
        data = log_path.read_bytes()
    except (FileNotFoundError, IsADirectoryError):
        return local_usage(())
    if len(data) > 4_000_000:
        return local_usage(())
    text = data.decode("utf-8", errors="replace")
    try:
        return local_usage(text.splitlines())
    except ValueError:
        return local_usage(())
