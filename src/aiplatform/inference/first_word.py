"""How long the Owner waits for chat: request to first token and first word (ADR-0002).

The worker service writes one JSON line per interactive call to ``first-word.jsonl`` in its log
folder. Adding build agents may not make chat slower than its target, and this is how that is
checked. A line holds times, counts and names of roles only, never any words of a call.
"""

import json
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aiplatform.inference.engine import Token
from aiplatform.inference.ledger import CallRecord
from aiplatform.inference.worker import Call

DEFAULT_PATH = Path.home() / "Library" / "Logs" / "aiplatform" / "mlx-worker" / "first-word.jsonl"
"""Next to the worker's own logs, in a folder the installer makes for the Owner."""

log = logging.getLogger("aiplatform.mlx-worker")


class FirstWord:
    """The first token and first word of one call, timed from when the service took it on."""

    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        """Start the clock."""
        self.clock = clock
        self.start = clock()
        self.first_token_ms: float | None = None
        self.first_word_ms: float | None = None

    def token(self, token: Token) -> None:
        """Note a token; only the first one, and the first with an answer in it, count."""
        if self.first_word_ms is not None:
            return
        passed = round((self.clock() - self.start) * 1000, 1)
        if self.first_token_ms is None:
            self.first_token_ms = passed
        if not token.reasoning and token.text.strip():
            self.first_word_ms = passed

    def line(self, call: Call, records: list[CallRecord]) -> dict[str, Any]:
        """The call as one line of the file.

        Args:
            call: The call; only its family and role are kept.
            records: The worker's records; empty when the call failed.

        Returns:
            The line. A call that ended before a token or a word has None there. ``streams``
            counts the calls running when this one started, itself included.
        """
        first = records[0] if records else None
        return {
            "time": datetime.now(UTC).isoformat(timespec="seconds"),
            "family": str(call.family),
            "role": call.role[:40],
            "first_token_ms": self.first_token_ms,
            "first_word_ms": self.first_word_ms,
            "prompt_tokens": first.prompt_tokens if first else None,
            "cached_tokens": first.cached_tokens if first else None,
            "streams": first.streams if first else None,
            "stop_reason": records[-1].stop_reason if records else "error",
        }


def append(path: Path, line: dict[str, Any]) -> None:
    """Add ``line`` to the file; a write error is logged and never reaches the call."""
    try:
        with path.open("a") as out:
            out.write(json.dumps(line) + "\n")
    except OSError as exc:
        log.warning("first-word time not written: %s", type(exc).__name__)
