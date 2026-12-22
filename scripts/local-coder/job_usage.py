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
        and ``tokens_out``.  When no valid line is found, ``calls`` is
        ``0`` and the three token values are ``None``.

    Raises:
        ValueError: When a line contains excessive digits that overflow
            during ``int()`` conversion.
    """
    calls = 0
    tokens_in: int | None = None
    cached_tokens: int | None = None
    tokens_out: int | None = None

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

    if calls == 0:
        return {
            "calls": 0,
            "tokens_in": None,
            "cached_tokens": None,
            "tokens_out": None,
        }

    return {
        "calls": calls,
        "tokens_in": tokens_in,
        "cached_tokens": cached_tokens,
        "tokens_out": tokens_out,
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
