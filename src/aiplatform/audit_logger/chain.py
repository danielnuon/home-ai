"""The audit record format and its hash chain (spec 10.10, 23.4).

Every record carries the hash of the one before it (``prev_sha256``) and its own hash
(``sha256``), computed over the record's canonical JSON without the ``sha256`` field. Changing,
removing, inserting or reordering any line therefore breaks the chain at that line. Cutting lines
off the end leaves a valid shorter chain, which is why the daily job posts an anchor (the latest
sequence number and hash) off the Mac; `verify_lines` checks against one when given.
"""

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

type Json = dict[str, Any]

GENESIS = "0" * 64
"""The ``prev_sha256`` of the first record."""

EVENT_FIELDS = frozenset(
    {
        "event",
        "component",
        "actor",
        "tool",
        "target",
        "args_masked",
        "decision",
        "result",
        "detail",
    }
)
"""The fields a service may send. The logger adds seq, time, service and the two hashes."""

MAX_EVENT_BYTES = 8 * 1024
MAX_STRING = 512
"""Long strings are refused: content belongs in the log only as a hash (spec 10.10)."""

MASKED_FIELDS = ("args_masked", "detail")
"""Fields the query socket leaves out of its answers."""


def canonical(record: Json) -> bytes:
    """The bytes a record's hash is computed over, and the bytes written to the log."""
    return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def seal(body: Json) -> Json:
    """Return the record with its ``sha256`` added."""
    return {**body, "sha256": hashlib.sha256(canonical(body)).hexdigest()}


def _strings_short(value: object) -> bool:
    if isinstance(value, str):
        return len(value) <= MAX_STRING
    if isinstance(value, dict):
        return all(_strings_short(v) for v in value.values())
    if isinstance(value, list):
        return all(_strings_short(v) for v in value)
    return True


def check_event(event: object) -> str | None:
    """Return why an event a service sent is refused, or None when it is acceptable."""
    if not isinstance(event, dict):
        return "not_an_object"
    if not isinstance(event.get("event"), str) or not event["event"]:
        return "missing_event"
    if not set(event) <= EVENT_FIELDS:
        return "unknown_field"
    if not _strings_short(event):
        return "string_too_long"
    if len(canonical(event)) > MAX_EVENT_BYTES:
        return "too_large"
    return None


@dataclass(frozen=True)
class Anchor:
    """A sequence number and the hash its record must have, kept somewhere off the Mac."""

    seq: int
    sha256: str

    @classmethod
    def parse(cls, text: str) -> "Anchor":
        """Read ``SEQ:SHA256``."""
        seq, _, digest = text.partition(":")
        return cls(int(seq), digest)


@dataclass(frozen=True)
class Verification:
    """The result of checking a chain: where it broke, if it did."""

    ok: bool
    records: int
    last_seq: int
    last_sha256: str
    error: str | None = None
    line: int | None = None


class _Walker:
    def __init__(self, anchor: Anchor | None) -> None:
        self.anchor = anchor
        self.seq = 0
        self.prev = GENESIS

    def fail(self, error: str, line: int | None) -> Verification:
        return Verification(False, self.seq, self.seq, self.prev, error, line)

    def step(self, raw: bytes) -> str | None:
        if not raw.endswith(b"\n"):
            return "partial_line"
        try:
            record = json.loads(raw)
        except ValueError:
            return "unparseable"
        if not isinstance(record, dict):
            return "unparseable"
        error = self._check(record)
        if error is None:
            self.seq, self.prev = record["seq"], record["sha256"]
            if self.anchor and self.anchor.seq == self.seq and self.anchor.sha256 != self.prev:
                return "anchor_mismatch"
        return error

    def _check(self, record: Json) -> str | None:
        if record.get("seq") != self.seq + 1:
            return "sequence_gap"
        if record.get("prev_sha256") != self.prev:
            return "chain_break"
        body = {k: v for k, v in record.items() if k != "sha256"}
        if seal(body)["sha256"] != record.get("sha256"):
            return "hash_mismatch"
        return None


def verify_lines(lines: Iterable[bytes], anchor: Anchor | None = None) -> Verification:
    """Check every line of a log, and, when given, that the anchor's record is still there."""
    walker = _Walker(anchor)
    for number, raw in enumerate(lines, start=1):
        error = walker.step(raw)
        if error:
            return walker.fail(error, number)
    if anchor and anchor.seq > walker.seq:
        return walker.fail("truncated", None)
    return Verification(True, walker.seq, walker.seq, walker.prev)


def verify_file(path: Path, anchor: Anchor | None = None) -> Verification:
    """Check a log file; a missing file is an empty, valid chain."""
    if not path.exists():
        return verify_lines([], anchor)
    with path.open("rb") as lines:
        return verify_lines(lines, anchor)
