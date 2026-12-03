"""``ledger.db``: the spend ledger and the ``calls`` table (spec 23.3, 8.8.1).

The model router is the only writer. A ``calls`` row holds counts and timings and never content:
`CallRecord` has no field that could carry text, and ``top_signals`` takes only signal names
from the difficulty router's fixed list.
"""

import json
import sqlite3
import threading
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

STOP_REASONS = ("finished", "cap", "budget", "loop", "preempted", "cancelled")

SIGNAL_NAMES = frozenset(
    {
        "owner_hint",
        "risk_class",
        "failed_gate",
        "step_type",
        "files_touched",
        "plan_depth",
        "output_schema",
        "prompt_size",
        "history",
        "role",
    }
)
"""The difficulty router's signals (8.10); the only words allowed in ``top_signals``."""

_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
  id INTEGER PRIMARY KEY, time TEXT NOT NULL,
  service TEXT NOT NULL CHECK (service IN ('cloud_llm','voice','media')),
  identity_json TEXT NOT NULL, work_item_idea_or_case TEXT, tokens_in INTEGER, tokens_out INTEGER,
  usd REAL NOT NULL DEFAULT 0 CHECK (usd >= 0), request_sha256 TEXT
);
CREATE TABLE IF NOT EXISTS budgets (
  scope TEXT NOT NULL, period TEXT NOT NULL, cap_usd REAL NOT NULL DEFAULT 0 CHECK (cap_usd >= 0),
  spent_usd REAL NOT NULL DEFAULT 0 CHECK (spent_usd >= 0), PRIMARY KEY (scope, period)
);
CREATE TABLE IF NOT EXISTS calls (
  id INTEGER PRIMARY KEY, time TEXT NOT NULL, model TEXT NOT NULL, family TEXT NOT NULL,
  role TEXT NOT NULL, task_id TEXT,
  local_or_cloud TEXT NOT NULL CHECK (local_or_cloud IN ('local','cloud')),
  prompt_tokens INTEGER NOT NULL, cached_tokens INTEGER NOT NULL, prefill_tokens INTEGER NOT NULL,
  reasoning_tokens INTEGER NOT NULL, answer_tokens INTEGER NOT NULL,
  prefill_ms REAL NOT NULL, decode_ms REAL NOT NULL, queue_wait_ms REAL NOT NULL,
  streams INTEGER NOT NULL, speculative_mode TEXT NOT NULL, acceptance_rate REAL,
  stop_reason TEXT NOT NULL CHECK (stop_reason IN (__STOPS__)),
  tier_nominated TEXT NOT NULL CHECK (tier_nominated IN ('T0','T1','T2','T3')),
  tier_served TEXT NOT NULL CHECK (tier_served IN ('T0','T1','T2','T3')),
  difficulty_score REAL, top_signals TEXT NOT NULL, router_version TEXT NOT NULL,
  cloud_refused_rule INTEGER, pool_mode TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS calls_family_time ON calls (family, time);
""".replace("__STOPS__", ",".join(f"'{s}'" for s in STOP_REASONS))


@dataclass
class CallRecord:
    """One model call, as 23.3 lists it, plus the pool mode it ran in (8.8.1)."""

    time: str
    model: str
    family: str
    role: str
    task_id: str | None = None
    local_or_cloud: str = "local"
    prompt_tokens: int = 0
    cached_tokens: int = 0
    prefill_tokens: int = 0
    reasoning_tokens: int = 0
    answer_tokens: int = 0
    prefill_ms: float = 0.0
    decode_ms: float = 0.0
    queue_wait_ms: float = 0.0
    streams: int = 1
    speculative_mode: str = "off"
    acceptance_rate: float | None = None
    stop_reason: str = "finished"
    tier_nominated: str = "T0"
    tier_served: str = "T0"
    difficulty_score: float | None = None
    top_signals: list[str] = field(default_factory=list)
    router_version: str = "rules-1"
    cloud_refused_rule: int | None = None
    pool_mode: str = "L"


class Ledger:
    """``ledger.db``, opened by the router."""

    def __init__(self, path: Path | str) -> None:
        """Open (and create) the ledger."""
        self.db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(_SCHEMA)
        self.lock = threading.Lock()

    def record(self, call: CallRecord) -> int:
        """Write one call; unknown signal names are refused so no text can enter."""
        unknown = [s for s in call.top_signals if s not in SIGNAL_NAMES]
        if unknown:
            raise ValueError(f"top_signals holds unknown names: {unknown}")
        row = asdict(call)
        row["top_signals"] = json.dumps(call.top_signals[:3])
        cols = ", ".join(row)
        marks = ", ".join(f":{k}" for k in row)
        with self.lock:
            cur = self.db.execute(f"INSERT INTO calls ({cols}) VALUES ({marks})", row)
        return int(cur.lastrowid or 0)

    def calls(self, **where: str) -> list[dict[str, object]]:
        """Rows of ``calls``, filtered by equal columns."""
        names = {f.name for f in fields(CallRecord)}
        bad = set(where) - names
        if bad:
            raise ValueError(f"unknown columns {sorted(bad)}")
        clause = " AND ".join(f"{k} = :{k}" for k in where) or "1"
        with self.lock:
            cur = self.db.execute(f"SELECT * FROM calls WHERE {clause} ORDER BY id", where)
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]

    def close(self) -> None:
        """Close the database."""
        self.db.close()
