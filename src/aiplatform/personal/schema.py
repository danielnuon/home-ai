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

# --- personal-restricted.db (Phase 10, decision 232) ------------------------------------------
#
# The restricted file takes version 1 above unchanged and then ``_R2``, which adds the
# restricted-only registers. Money is integer cents everywhere, never REAL, so "figures from
# code" can be compared exactly (25.2). Transactions, balances and holdings carry no principal
# of their own: they inherit their account's (20.4). Triggers hold principal separation:
# a lease, tenant or rent-ledger row never belongs to a different principal than its unit, and
# an inter-principal link joins two transactions of different principals with opposite amounts.

_IMPORT_FORMAT = "'csv','ofx','qfx'"
_LEASE_STATUS = "'pending','active','ended'"
_RENT_KIND = "'charge','payment','late_fee','credit','deposit','deposit_return'"

_R2 = """
CREATE TABLE import_batches (
  id TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id),
  source_file TEXT NOT NULL, source_sha256 TEXT NOT NULL CHECK (length(source_sha256) = 64),
  format TEXT NOT NULL CHECK (format IN (%(import_format)s)),
  rows_read INTEGER NOT NULL CHECK (rows_read >= 0),
  rows_added INTEGER NOT NULL CHECK (rows_added >= 0),
  rows_duplicate INTEGER NOT NULL CHECK (rows_duplicate >= 0),
  imported TEXT NOT NULL, actor TEXT NOT NULL,
  CHECK (rows_added + rows_duplicate = rows_read)
);
CREATE UNIQUE INDEX one_import_per_file ON import_batches(account_id, source_sha256);
CREATE TABLE transactions (
  id TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id),
  date TEXT NOT NULL CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[01][0-9]-[0-3][0-9]'),
  amount_cents INTEGER NOT NULL CHECK (amount_cents <> 0), payee TEXT NOT NULL,
  category TEXT, inter_principal_link TEXT REFERENCES transactions(id),
  matched_case_id TEXT REFERENCES cases(id), batch_id TEXT REFERENCES import_batches(id),
  source_file TEXT NOT NULL, source_row INTEGER NOT NULL CHECK (source_row >= 1),
  fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64),
  CHECK (inter_principal_link IS NULL OR inter_principal_link <> id)
);
CREATE UNIQUE INDEX transactions_dedupe ON transactions(account_id, fingerprint);
CREATE INDEX transactions_by_date ON transactions(account_id, date);
CREATE TABLE balances (
  id TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id),
  as_of TEXT NOT NULL CHECK (as_of GLOB '[0-9][0-9][0-9][0-9]-[01][0-9]-[0-3][0-9]'),
  balance_cents INTEGER NOT NULL, batch_id TEXT REFERENCES import_batches(id),
  source_file TEXT NOT NULL
);
CREATE UNIQUE INDEX one_balance_per_day ON balances(account_id, as_of);
CREATE TABLE holdings (
  id TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id),
  as_of TEXT NOT NULL, ticker TEXT NOT NULL CHECK (ticker = upper(ticker) AND length(ticker) > 0),
  quantity_micro INTEGER NOT NULL CHECK (quantity_micro >= 0),
  cost_basis_cents INTEGER CHECK (cost_basis_cents IS NULL OR cost_basis_cents >= 0),
  source_file TEXT NOT NULL, source_row INTEGER NOT NULL CHECK (source_row >= 1)
);
CREATE TABLE units (
  id TEXT PRIMARY KEY, domain TEXT NOT NULL DEFAULT 'rental' CHECK (domain = 'rental'),
  principal TEXT NOT NULL REFERENCES principals(id), name TEXT NOT NULL,
  address TEXT NOT NULL, details_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE leases (
  id TEXT PRIMARY KEY, unit_id TEXT NOT NULL REFERENCES units(id),
  principal TEXT NOT NULL REFERENCES principals(id),
  start TEXT NOT NULL, end TEXT, rent_cents INTEGER NOT NULL CHECK (rent_cents > 0),
  due_day INTEGER NOT NULL DEFAULT 1 CHECK (due_day BETWEEN 1 AND 28),
  deposit_cents INTEGER NOT NULL DEFAULT 0 CHECK (deposit_cents >= 0),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN (%(lease_status)s)),
  document_id TEXT REFERENCES documents(id),
  CHECK (end IS NULL OR end >= start)
);
CREATE TABLE tenants (
  id TEXT PRIMARY KEY, lease_id TEXT NOT NULL REFERENCES leases(id),
  principal TEXT NOT NULL REFERENCES principals(id), name TEXT NOT NULL,
  contact_id TEXT REFERENCES contacts(id)
);
CREATE TABLE rent_ledger (
  id TEXT PRIMARY KEY, lease_id TEXT NOT NULL REFERENCES leases(id),
  period TEXT NOT NULL CHECK (period GLOB '[0-9][0-9][0-9][0-9]-[01][0-9]'),
  kind TEXT NOT NULL CHECK (kind IN (%(rent_kind)s)),
  amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
  date TEXT NOT NULL, transaction_id TEXT REFERENCES transactions(id), note TEXT
);
CREATE INDEX rent_by_lease ON rent_ledger(lease_id, period);

CREATE TRIGGER lease_principal_ins BEFORE INSERT ON leases
WHEN NEW.principal IS NOT (SELECT principal FROM units WHERE id = NEW.unit_id)
BEGIN SELECT RAISE(ABORT, 'principal separation: lease and unit differ'); END;
CREATE TRIGGER lease_principal_upd BEFORE UPDATE OF principal, unit_id ON leases
WHEN NEW.principal IS NOT (SELECT principal FROM units WHERE id = NEW.unit_id)
BEGIN SELECT RAISE(ABORT, 'principal separation: lease and unit differ'); END;
CREATE TRIGGER unit_principal_upd BEFORE UPDATE OF principal ON units
WHEN EXISTS (SELECT 1 FROM leases WHERE unit_id = NEW.id AND principal IS NOT NEW.principal)
BEGIN SELECT RAISE(ABORT, 'principal separation: unit has leases of another principal'); END;
CREATE TRIGGER tenant_principal_ins BEFORE INSERT ON tenants
WHEN NEW.principal IS NOT (SELECT principal FROM leases WHERE id = NEW.lease_id)
BEGIN SELECT RAISE(ABORT, 'principal separation: tenant and lease differ'); END;
CREATE TRIGGER tenant_principal_upd BEFORE UPDATE OF principal, lease_id ON tenants
WHEN NEW.principal IS NOT (SELECT principal FROM leases WHERE id = NEW.lease_id)
BEGIN SELECT RAISE(ABORT, 'principal separation: tenant and lease differ'); END;
CREATE TRIGGER lease_principal_tenants BEFORE UPDATE OF principal ON leases
WHEN EXISTS (SELECT 1 FROM tenants WHERE lease_id = NEW.id AND principal IS NOT NEW.principal)
BEGIN SELECT RAISE(ABORT, 'principal separation: lease has tenants of another principal'); END;

CREATE TRIGGER inter_principal_link_check BEFORE UPDATE OF inter_principal_link ON transactions
WHEN NEW.inter_principal_link IS NOT NULL AND (
  NOT EXISTS (SELECT 1 FROM transactions WHERE id = NEW.inter_principal_link)
  OR (SELECT principal FROM accounts WHERE id = NEW.account_id) IS
     (SELECT a.principal FROM transactions t JOIN accounts a ON a.id = t.account_id
      WHERE t.id = NEW.inter_principal_link)
  OR NEW.amount_cents <> -(SELECT amount_cents FROM transactions
                           WHERE id = NEW.inter_principal_link))
BEGIN SELECT RAISE(ABORT, 'inter-principal link must join opposite amounts of two principals');
END;
CREATE TRIGGER inter_principal_link_ins BEFORE INSERT ON transactions
WHEN NEW.inter_principal_link IS NOT NULL
BEGIN SELECT RAISE(ABORT, 'set inter_principal_link by update, on both sides'); END;
CREATE TRIGGER account_principal_upd BEFORE UPDATE OF principal ON accounts
WHEN NEW.principal IS NOT OLD.principal
  AND EXISTS (SELECT 1 FROM transactions WHERE account_id = NEW.id)
BEGIN SELECT RAISE(ABORT, 'principal separation: account already has transactions'); END;
"""

_R3 = """
CREATE TABLE budgets (
  id TEXT PRIMARY KEY, principal TEXT NOT NULL REFERENCES principals(id),
  category TEXT NOT NULL CHECK (length(category) > 0),
  cents INTEGER NOT NULL CHECK (cents >= 0),
  start_month TEXT NOT NULL CHECK (start_month GLOB '[0-9][0-9][0-9][0-9]-[01][0-9]'),
  end_month TEXT CHECK (end_month IS NULL OR end_month >= start_month)
);
CREATE UNIQUE INDEX one_budget_per_start ON budgets(principal, category, start_month);
"""
"""Monthly budgets per principal and category (20.9, decision 233). A budget applies from
``start_month`` until ``end_month`` (inclusive) or open-ended; for a month, the row with the
latest ``start_month`` that covers it wins. Owner-only: agents never write budgets."""

RESTRICTED_MIGRATIONS: tuple[str, ...] = (
    MIGRATIONS[0],
    _R2 % {"import_format": _IMPORT_FORMAT, "lease_status": _LEASE_STATUS, "rent_kind": _RENT_KIND},
    _R3,
)
"""``personal-restricted.db``: the internal schema (version 1) plus the restricted registers."""

RESTRICTED_ONLY = frozenset(
    {"import_batches", "transactions", "balances", "holdings", "units", "leases", "tenants",
     "rent_ledger", "budgets"}
)  # fmt: skip
"""Tables that exist only in the restricted file (23.5); ``personal.db`` never has them."""

RESTRICTED_TRACKED = TRACKED | (RESTRICTED_ONLY - {"import_batches"})
"""Tracked tables in the restricted file. An import batch is itself the record of a write."""
