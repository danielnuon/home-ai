"""`gate.db` (spec 23.2): the gate's own database, written only by the gate (user `aigate`).

The tables follow 23.2. Five more hold the gate's short-lived working state: `challenges` and
`proofs` for step-ups, `release_challenges` for installs (decision 225; a table of its
own, so an existing `gate.db` needs no migration), `desk_codes` for the first passkey, and
`request_log` for the approval-fatigue limit (spec 11.4), and `recipient_flags` for tenants
and leads, whose messages are always T3 (11.6, Phase 16). Tokens, proofs and desk codes are
stored as SHA-256 hashes only, so a copy of the database grants nothing.
"""

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    class TEXT NOT NULL CHECK (class IN ('P', 'R', 'C')),
    data_class TEXT NOT NULL CHECK (data_class IN ('public', 'internal', 'restricted')),
    principal TEXT,
    task_id TEXT NOT NULL,
    action_json TEXT NOT NULL,
    action_sha256 TEXT NOT NULL,
    requested_by TEXT NOT NULL,
    rendered_card TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN
        ('pending', 'approved', 'denied', 'expired', 'lapsed', 'used', 'cancelled')),
    requested_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    decided_by TEXT,
    decided_via TEXT CHECK (decided_via IN
        ('discord', 'discord_totp', 'control_center', 'passkey', 'voice', 'cli')),
    decided_at REAL,
    token_hash TEXT,
    used_at REAL
);
CREATE INDEX IF NOT EXISTS approvals_by_task ON approvals (task_id, action_sha256);

CREATE TABLE IF NOT EXISTS request_log (
    task_id TEXT NOT NULL,
    at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    updated_via TEXT NOT NULL CHECK (updated_via IN
        ('defaults', 'discord', 'control_center', 'desk')),
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS settings_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL,
    old_value_json TEXT NOT NULL,
    new_value_json TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('tighten', 'loosen', 'neutral')),
    proof TEXT NOT NULL CHECK (proof IN ('none', 'totp', 'passkey', 'desk')),
    via TEXT NOT NULL CHECK (via IN ('discord', 'control_center', 'desk')),
    time REAL NOT NULL,
    reverted_by INTEGER REFERENCES settings_history (id)
);

CREATE TABLE IF NOT EXISTS passkeys (
    credential_id TEXT PRIMARY KEY,
    public_key BLOB NOT NULL,
    algorithm INTEGER NOT NULL,
    sign_count INTEGER NOT NULL DEFAULT 0,
    label TEXT NOT NULL,
    created REAL NOT NULL,
    last_used REAL
);

CREATE TABLE IF NOT EXISTS totp (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    secret_ref TEXT NOT NULL,
    last_used_step INTEGER NOT NULL DEFAULT -1,
    failures_json TEXT NOT NULL DEFAULT '[]',
    locked_until REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS contacts_allowlist (
    address TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    domain TEXT NOT NULL,
    principal TEXT NOT NULL,
    allowed_kinds TEXT NOT NULL,
    approval_id TEXT NOT NULL,
    added REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS recipient_flags (
    address TEXT PRIMARY KEY,
    flag TEXT NOT NULL CHECK (flag IN ('tenant', 'lead')),
    added REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS approval_batches (
    id TEXT PRIMARY KEY,
    approval_ids TEXT NOT NULL,
    task_id TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS control_requests (
    id TEXT PRIMARY KEY,
    action TEXT NOT NULL CHECK (action IN
        ('stop_all', 'stop_workspace', 'resume', 'restart_service', 'end_image_mode')),
    target TEXT,
    requested_via TEXT NOT NULL,
    decided_via TEXT,
    status TEXT NOT NULL CHECK (status IN ('done', 'refused')),
    signed_record_path TEXT,
    at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS controls (
    key TEXT PRIMARY KEY CHECK (key IN ('kill_switch', 'cloud_overrides')),
    value_json TEXT NOT NULL,
    set_by TEXT NOT NULL,
    set_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS challenges (
    challenge TEXT PRIMARY KEY,
    purpose TEXT NOT NULL CHECK (purpose IN ('step_up', 'register')),
    expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS release_challenges (
    challenge TEXT PRIMARY KEY,
    descriptor_json TEXT NOT NULL,
    expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS proofs (
    proof_hash TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('passkey', 'totp', 'desk')),
    expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS desk_codes (
    code_hash TEXT PRIMARY KEY,
    expires_at REAL NOT NULL
);
"""


def open_db(path: Path | str) -> sqlite3.Connection:
    """Open `gate.db`, creating its tables, in autocommit mode with WAL.

    Args:
        path: The database file, or ":memory:" for tests.

    Returns:
        A connection whose transactions are opened explicitly with `BEGIN IMMEDIATE`.
    """
    db = sqlite3.connect(str(path), isolation_level=None, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    if str(path) != ":memory:":
        db.execute("PRAGMA journal_mode = WAL")
    db.executescript(SCHEMA)
    return db
