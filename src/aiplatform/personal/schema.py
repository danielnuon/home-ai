"""The ``personal.db`` schema for internal domains (spec 23.5, 20.3, 20.4, 20.12, 15.9).

Migrations follow the ``tasks.db`` rules: applied in order, recorded in ``PRAGMA user_version``,
never edited once released. ``personal-restricted.db`` takes the same schema plus the
restricted-only tables (transactions, holdings, rental records) in Phase 10, so they are not
created here.

Invariants held by the database itself, so a bad write fails at once:

- every record carries a principal that exists (20.4: "a record without a principal is
  rejected"); ``rules``, ``suppression`` and ``record_history`` carry none, and a brief's NULL
  principal means ``all``;
- statuses, kinds and sources come from the spec's vocabularies;
- ``memory_events`` has no text column at all (15.9: hashes only);
- a history row names its table and record, and ``reverted_by`` points at the history row that
  undid it (20.12).
"""

_CASE_STATUS = "'open','waiting_on_owner','waiting_on_third_party','scheduled','done','cancelled'"
_CASE_SOURCE = "'owner','email','file','obligation'"
_RELATIONSHIP = "'self','parent'"
_CONTACT_KIND = "'vendor','provider','tenant','lead','family','client'"
_ASSET_KIND = "'home_system','appliance','vehicle'"
_RULE_KIND = "'categorization','routing'"
_RULE_SOURCE = "'owner_correction','setup'"
_BRIEF_KIND = "'daily','weekly','monthly'"
_MEMORY_SCOPE = "'owner','domain','space','product','idea','lead'"
_MEMORY_KIND = "'fact','preference','avoid'"
_MEMORY_SOURCE = "'owner_said','learned','owner_confirmed','imported','closing'"
_MEMORY_STATUS = "'active','proposed','superseded'"
_MEMORY_ACTION = "'save','learn','confirm','edit','pin','use','forget','reset','import','export'"

_V1 = """
CREATE TABLE principals (
  id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
  relationship TEXT NOT NULL CHECK (relationship IN (%(relationship)s)), color TEXT
);
CREATE UNIQUE INDEX one_self ON principals(relationship) WHERE relationship = 'self';
CREATE TABLE cases (
  id TEXT PRIMARY KEY, domain TEXT NOT NULL,
  principal TEXT NOT NULL REFERENCES principals(id), title TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN (%(case_status)s)),
  due TEXT, next_action TEXT, assignee TEXT NOT NULL DEFAULT 'owner',
  source TEXT NOT NULL CHECK (source IN (%(case_source)s)), expected_amount REAL,
  links_json TEXT NOT NULL DEFAULT '{}', thread_id TEXT,
  created TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE INDEX cases_open ON cases(principal, status, due);
CREATE TABLE assets (
  id TEXT PRIMARY KEY, domain TEXT NOT NULL,
  principal TEXT NOT NULL REFERENCES principals(id),
  kind TEXT NOT NULL CHECK (kind IN (%(asset_kind)s)), name TEXT NOT NULL,
  details_json TEXT NOT NULL DEFAULT '{}', warranty_end TEXT,
  odometer INTEGER CHECK (odometer IS NULL OR odometer >= 0)
);
CREATE TABLE documents (
  id TEXT PRIMARY KEY, domain TEXT NOT NULL,
  principal TEXT NOT NULL REFERENCES principals(id), path TEXT NOT NULL,
  sha256 TEXT NOT NULL CHECK (length(sha256) = 64), kind TEXT, document_date TEXT, expires TEXT,
  extracted_json TEXT NOT NULL DEFAULT '{}', case_id TEXT REFERENCES cases(id)
);
CREATE TABLE obligations (
  id TEXT PRIMARY KEY, domain TEXT NOT NULL,
  principal TEXT NOT NULL REFERENCES principals(id), title TEXT NOT NULL,
  rule TEXT NOT NULL, lead_days INTEGER NOT NULL DEFAULT 7 CHECK (lead_days >= 0),
  last_done TEXT, next_due TEXT,
  asset_id TEXT REFERENCES assets(id), document_id TEXT REFERENCES documents(id)
);
CREATE TABLE contacts (
  id TEXT PRIMARY KEY, domain TEXT NOT NULL,
  principal TEXT NOT NULL REFERENCES principals(id), name TEXT NOT NULL,
  emails TEXT NOT NULL DEFAULT '[]', phones TEXT NOT NULL DEFAULT '[]',
  kind TEXT NOT NULL CHECK (kind IN (%(contact_kind)s)), notes TEXT
);
CREATE TABLE accounts (
  id TEXT PRIMARY KEY, domain TEXT NOT NULL,
  principal TEXT NOT NULL REFERENCES principals(id), institution TEXT NOT NULL,
  type TEXT NOT NULL, last4 TEXT CHECK (last4 IS NULL OR length(last4) = 4),
  statement_cadence TEXT
);
CREATE TABLE leads (
  id TEXT PRIMARY KEY, domain TEXT NOT NULL DEFAULT 'business',
  principal TEXT NOT NULL REFERENCES principals(id), name TEXT NOT NULL,
  contact_id TEXT REFERENCES contacts(id), status TEXT NOT NULL, notes TEXT,
  created TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE TABLE projects (
  id TEXT PRIMARY KEY, domain TEXT NOT NULL DEFAULT 'business',
  principal TEXT NOT NULL REFERENCES principals(id), name TEXT NOT NULL,
  client_contact_id TEXT REFERENCES contacts(id), status TEXT NOT NULL, due TEXT,
  created TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE TABLE suppression (
  address TEXT PRIMARY KEY, reason TEXT NOT NULL, added TEXT NOT NULL
);
CREATE TABLE rules (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN (%(rule_kind)s)),
  match_json TEXT NOT NULL, result_json TEXT NOT NULL,
  source TEXT NOT NULL CHECK (source IN (%(rule_source)s)),
  created TEXT NOT NULL, confirmed INTEGER NOT NULL DEFAULT 0 CHECK (confirmed IN (0, 1))
);
CREATE TABLE record_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT, table_name TEXT NOT NULL, record_id TEXT NOT NULL,
  before_json TEXT, after_json TEXT, actor TEXT NOT NULL, tier TEXT NOT NULL DEFAULT 'T1',
  time TEXT NOT NULL, reverted_by INTEGER REFERENCES record_history(id),
  CHECK (before_json IS NOT NULL OR after_json IS NOT NULL)
);
CREATE INDEX history_by_record ON record_history(table_name, record_id, id);
CREATE TABLE briefs (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN (%(brief_kind)s)),
  period TEXT NOT NULL, principal TEXT REFERENCES principals(id), path TEXT NOT NULL
);
CREATE TABLE spaces (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, lead TEXT NOT NULL, domain TEXT,
  principal TEXT NOT NULL REFERENCES principals(id), instructions TEXT NOT NULL DEFAULT '',
  use_general_memory INTEGER NOT NULL DEFAULT 1 CHECK (use_general_memory IN (0, 1)),
  created TEXT NOT NULL, archived_at TEXT
);
CREATE TABLE memories (
  id TEXT PRIMARY KEY, scope TEXT NOT NULL CHECK (scope IN (%(memory_scope)s)),
  scope_id TEXT, domain TEXT, principal TEXT NOT NULL REFERENCES principals(id),
  kind TEXT NOT NULL CHECK (kind IN (%(memory_kind)s)),
  text TEXT NOT NULL CHECK (length(text) <= 300),
  source TEXT NOT NULL CHECK (source IN (%(memory_source)s)),
  source_thread_id TEXT, source_message_sha256 TEXT,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN (%(memory_status)s)),
  supersedes_id TEXT REFERENCES memories(id),
  pinned INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1)),
  created TEXT NOT NULL, updated TEXT NOT NULL, last_used TEXT,
  use_count INTEGER NOT NULL DEFAULT 0 CHECK (use_count >= 0)
);
CREATE TABLE memory_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, memory_id TEXT NOT NULL,
  action TEXT NOT NULL CHECK (action IN (%(memory_action)s)),
  before_sha256 TEXT, after_sha256 TEXT, actor TEXT NOT NULL, thread_id TEXT, time TEXT NOT NULL
);
"""

_VOCABULARY = {
    "relationship": _RELATIONSHIP,
    "case_status": _CASE_STATUS,
    "case_source": _CASE_SOURCE,
    "asset_kind": _ASSET_KIND,
    "contact_kind": _CONTACT_KIND,
    "rule_kind": _RULE_KIND,
    "rule_source": _RULE_SOURCE,
    "brief_kind": _BRIEF_KIND,
    "memory_scope": _MEMORY_SCOPE,
    "memory_kind": _MEMORY_KIND,
    "memory_source": _MEMORY_SOURCE,
    "memory_status": _MEMORY_STATUS,
    "memory_action": _MEMORY_ACTION,
}

MIGRATIONS: tuple[str, ...] = (_V1 % _VOCABULARY,)
"""Each entry moves the schema up one version; entry 0 creates version 1."""

TRACKED = frozenset(
    {"principals", "cases", "obligations", "assets", "contacts", "accounts", "documents",
     "leads", "projects", "rules", "spaces"}
)  # fmt: skip
"""Tables whose every write goes through `Records` and keeps a history row (20.12). Memory
items keep their own hash-only trail in ``memory_events`` instead (15.9)."""
