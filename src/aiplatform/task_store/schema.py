"""The ``tasks.db`` schema (spec 23.1, 23.7), threads and sessions included (spec 15.8).

Migrations are applied in order and recorded in ``PRAGMA user_version``; a released migration is
never edited, only followed by a new one. The CHECK constraints hold the state vocabularies of
15.8.2 to 15.8.4 and the invariants the engine relies on, so a bad write fails in the database
and not later in a view:

- a thread has at most one lead session that has not ended (15.8.1);
- a session belongs to exactly one thread or one scheduled run (15.8.1);
- a sub-agent session has a task and is never ``idle`` (15.8.2);
- ``waiting`` names what it waits on, ``paused`` who paused it, ``ended`` why it ended.

Thread states are derived by the engine (15.8.3); the column stores the latest derivation for
boards and filters, and ``thread_events`` records each change. The ``employees`` view of 23.7
joins role files, which arrive with the pipeline engine, so it is not created here.
"""

_SESSION_STATES = "'queued','running','waiting','paused','blocked','idle','hibernated','ended'"
_WAITING_ON = "'owner','gate','agent','resource','third_party','time'"
_BLOCKED = "'rework_limit','budget','rounds','stalled','dependency','policy_denied',"
_BLOCKED += "'resource_lost','failed'"
_THREAD_STATES = "'blocked','needs_owner','paused','working','review_ready','waiting','idle',"
_THREAD_STATES += "'resolved','archived'"
_THREAD_KINDS = "'conversation','case','idea','work_item','support','incident','maintenance_batch'"
_DATA_CLASSES = "'public','internal','restricted'"
_END_REASONS = "'completed','failed','cancelled','timed_out','stalled','superseded',"
_END_REASONS += "'thread_resolved'"

_V1_WORK = """
CREATE TABLE ideas (
  id TEXT PRIMARY KEY, slug TEXT NOT NULL UNIQUE, thread_id TEXT REFERENCES threads(id),
  state TEXT NOT NULL, data_class TEXT NOT NULL CHECK (data_class IN (%(classes)s)),
  cloud INTEGER NOT NULL DEFAULT 0 CHECK (cloud IN (0, 1)), readiness_json TEXT,
  created TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE TABLE assumptions (
  id TEXT PRIMARY KEY, idea_id TEXT NOT NULL REFERENCES ideas(id), text TEXT NOT NULL,
  impact TEXT, evidence_grade TEXT, status TEXT NOT NULL,
  accepted_by_owner INTEGER NOT NULL DEFAULT 0 CHECK (accepted_by_owner IN (0, 1))
);
CREATE TABLE work_items (
  id TEXT PRIMARY KEY, product TEXT NOT NULL,
  origin TEXT NOT NULL CHECK (origin IN ('handoff','direct','maintenance','incident')),
  risk_class TEXT NOT NULL CHECK (risk_class IN ('R0','R1','R2','R3')),
  state TEXT NOT NULL, current_stage TEXT,
  budget_usd REAL NOT NULL DEFAULT 0 CHECK (budget_usd >= 0),
  spent_usd REAL NOT NULL DEFAULT 0 CHECK (spent_usd >= 0),
  reduced_assurance INTEGER NOT NULL DEFAULT 0 CHECK (reduced_assurance IN (0, 1)),
  paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0, 1)),
  created TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE TABLE stages (
  id TEXT PRIMARY KEY, work_item_id TEXT NOT NULL REFERENCES work_items(id),
  stage TEXT NOT NULL, role TEXT NOT NULL, status TEXT NOT NULL,
  started TEXT, finished TEXT, evidence_path TEXT
);
CREATE TABLE gates (
  id TEXT PRIMARY KEY, work_item_id TEXT REFERENCES work_items(id),
  idea_id TEXT REFERENCES ideas(id), gate TEXT NOT NULL, status TEXT NOT NULL,
  approval_id TEXT, evidence_path TEXT,
  CHECK ((work_item_id IS NULL) <> (idea_id IS NULL))
);
CREATE TABLE tasks (
  id TEXT PRIMARY KEY, parent TEXT NOT NULL, role TEXT NOT NULL, model_tier TEXT,
  state TEXT NOT NULL CHECK (state IN (%(session_states)s)),
  time_box TEXT, tokens_used INTEGER NOT NULL DEFAULT 0, usd_used REAL NOT NULL DEFAULT 0,
  result_path TEXT, thread_id TEXT REFERENCES threads(id), session_id TEXT
);
CREATE TABLE review_requests (
  id TEXT PRIMARY KEY, work_item_id TEXT, finding_id TEXT, repo TEXT NOT NULL,
  base_commit TEXT NOT NULL, head_commit TEXT NOT NULL, diff_sha256 TEXT NOT NULL,
  ci_evidence_path TEXT, review_path TEXT, status TEXT NOT NULL, forge_pr_url TEXT,
  forge_head_commit TEXT, forge_state TEXT
);
CREATE TABLE findings (
  id TEXT PRIMARY KEY, repo TEXT NOT NULL, location TEXT, category TEXT, severity TEXT,
  confidence TEXT, blast_radius TEXT, effort TEXT, priority TEXT, status TEXT NOT NULL, link TEXT
);
CREATE TABLE runs (
  id TEXT PRIMARY KEY, job_id TEXT NOT NULL, started TEXT NOT NULL, finished TEXT,
  outcome TEXT, skipped_reason TEXT
);
CREATE TABLE owner_commands (
  id TEXT PRIMARY KEY, source TEXT NOT NULL CHECK (source IN ('control_center','chat')),
  session_id TEXT, command TEXT NOT NULL, target TEXT, result TEXT, time TEXT NOT NULL
);
CREATE TABLE agent_tokens (
  token_hash TEXT PRIMARY KEY CHECK (length(token_hash) = 64),
  identity_json TEXT NOT NULL, expires TEXT NOT NULL
);
"""

_V1_THREADS = """
CREATE TABLE threads (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN (%(kinds)s)), unit_id TEXT,
  lead TEXT NOT NULL, parent_thread TEXT REFERENCES threads(id), discord_thread_id TEXT,
  data_class TEXT NOT NULL CHECK (data_class IN (%(classes)s)), principal TEXT,
  state TEXT NOT NULL DEFAULT 'idle' CHECK (state IN (%(thread_states)s)), state_reason TEXT,
  waiting_on TEXT CHECK (waiting_on IS NULL OR waiting_on IN (%(waiting_on)s)),
  blocked_code TEXT CHECK (blocked_code IS NULL OR blocked_code IN (%(blocked)s)),
  wake_at TEXT, opened_via TEXT, created TEXT NOT NULL, last_activity TEXT NOT NULL,
  resolved_at TEXT, outcome TEXT, summary_ref TEXT, archived_at TEXT,
  reopen_count INTEGER NOT NULL DEFAULT 0 CHECK (reopen_count >= 0),
  space_id TEXT, temporary INTEGER NOT NULL DEFAULT 0 CHECK (temporary IN (0, 1)),
  learn INTEGER NOT NULL DEFAULT 1 CHECK (learn IN (0, 1)),
  CHECK (state <> 'blocked' OR blocked_code IS NOT NULL),
  CHECK (state NOT IN ('resolved','archived') OR resolved_at IS NOT NULL),
  CHECK (state <> 'archived' OR archived_at IS NOT NULL)
);
CREATE INDEX threads_by_state ON threads(state, last_activity);
CREATE TABLE sessions (
  id TEXT PRIMARY KEY, thread_id TEXT REFERENCES threads(id), run_id TEXT REFERENCES runs(id),
  kind TEXT NOT NULL CHECK (kind IN ('lead','sub_agent')), employee TEXT NOT NULL,
  task_id TEXT REFERENCES tasks(id),
  front_end TEXT CHECK (front_end IS NULL OR front_end IN ('discord','web','both')),
  detail_level TEXT NOT NULL DEFAULT 'full',
  state TEXT NOT NULL CHECK (state IN (%(session_states)s)),
  waiting_on TEXT CHECK (waiting_on IS NULL OR waiting_on IN (%(waiting_on)s)),
  paused_by TEXT CHECK (paused_by IS NULL OR paused_by IN ('owner','away','stop','overrun')),
  blocked_code TEXT CHECK (blocked_code IS NULL OR blocked_code IN (%(blocked)s)),
  started TEXT NOT NULL, last_event TEXT, ended TEXT,
  end_reason TEXT CHECK (end_reason IS NULL OR end_reason IN (%(end_reasons)s)),
  CHECK ((thread_id IS NULL) <> (run_id IS NULL)),
  CHECK (kind = 'lead' OR task_id IS NOT NULL),
  CHECK (kind = 'lead' OR state <> 'idle'),
  CHECK ((state = 'waiting') = (waiting_on IS NOT NULL)),
  CHECK ((state = 'paused') = (paused_by IS NOT NULL)),
  CHECK (state <> 'blocked' OR blocked_code IS NOT NULL),
  CHECK ((state = 'ended') = (end_reason IS NOT NULL AND ended IS NOT NULL))
);
CREATE UNIQUE INDEX one_open_lead_per_thread ON sessions(thread_id)
  WHERE kind = 'lead' AND state <> 'ended';
CREATE INDEX sessions_by_thread ON sessions(thread_id, state);
CREATE TABLE thread_events (
  id INTEGER PRIMARY KEY, thread_id TEXT NOT NULL REFERENCES threads(id),
  session_id TEXT REFERENCES sessions(id), from_state TEXT, to_state TEXT NOT NULL,
  cause TEXT NOT NULL, actor TEXT NOT NULL, time TEXT NOT NULL
);
CREATE INDEX thread_events_by_thread ON thread_events(thread_id, time);
CREATE TABLE routes (
  id TEXT PRIMARY KEY, message_sha256 TEXT NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('discord','web_chat','guide')),
  candidates_json TEXT, decision TEXT NOT NULL, confidence REAL, rule_id TEXT,
  thread_id TEXT REFERENCES threads(id), moved_to TEXT, time TEXT NOT NULL
);
"""

_V1_LIVE = """
CREATE TABLE interventions (
  id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id), employee TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('note','pause','redirect','stop')), text_hash TEXT,
  via TEXT NOT NULL CHECK (via IN ('discord','control_center')), time TEXT NOT NULL, effect TEXT
);
CREATE TABLE employee_metrics (
  employee TEXT NOT NULL, day TEXT NOT NULL, tasks INTEGER, first_pass INTEGER,
  rework INTEGER, corrections INTEGER, escalations INTEGER, avg_duration_s REAL,
  queue_wait_s REAL, tokens_local INTEGER, tokens_cloud INTEGER, usd REAL,
  eval_golden REAL, eval_seeded REAL, impact REAL, PRIMARY KEY (employee, day)
);
CREATE TABLE reviews (
  id TEXT PRIMARY KEY, employee TEXT NOT NULL, month TEXT NOT NULL, path TEXT,
  proposals_json TEXT
);
CREATE TABLE status_cards (
  item_id TEXT NOT NULL,
  item_kind TEXT NOT NULL CHECK (item_kind IN ('idea','work_item','case')),
  discord_message_id TEXT, last_rendered TEXT, stage TEXT, eta_low TEXT, eta_high TEXT,
  PRIMARY KEY (item_kind, item_id)
);
CREATE TABLE decisions (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, criteria TEXT, decided_by TEXT NOT NULL,
  reviewed_by TEXT, status TEXT NOT NULL CHECK (status IN
    ('pending_review','in_effect','pending_window','vetoed','reversed','superseded')),
  effect TEXT NOT NULL CHECK (effect IN ('immediate','after_window')), window_ends TEXT,
  alert_ids TEXT, acknowledged_at TEXT, veto_reason TEXT, record_path TEXT
);
"""

_VOCABULARY = {
    "session_states": _SESSION_STATES,
    "waiting_on": _WAITING_ON,
    "blocked": _BLOCKED,
    "thread_states": _THREAD_STATES,
    "kinds": _THREAD_KINDS,
    "classes": _DATA_CLASSES,
    "end_reasons": _END_REASONS,
}

_V2_FRONT_DOOR = """
DROP INDEX one_open_lead_per_thread;
CREATE UNIQUE INDEX one_open_lead_per_thread ON sessions(thread_id, detail_level)
  WHERE kind = 'lead' AND state <> 'ended';
ALTER TABLE threads ADD COLUMN title TEXT;
ALTER TABLE threads ADD COLUMN head_turn TEXT;
CREATE TABLE turns (
  id TEXT PRIMARY KEY, thread_id TEXT NOT NULL REFERENCES threads(id),
  session_id TEXT REFERENCES sessions(id), parent_id TEXT REFERENCES turns(id),
  author TEXT NOT NULL CHECK (author IN ('owner','lead','tool')),
  front_end TEXT NOT NULL CHECK (front_end IN ('discord','web')),
  detail_level TEXT NOT NULL CHECK (detail_level IN ('full','summary','counts')),
  text TEXT NOT NULL, tool TEXT,
  state TEXT NOT NULL DEFAULT 'done' CHECK (state IN ('streaming','done','stopped')),
  time TEXT NOT NULL,
  CHECK ((author = 'tool') = (tool IS NOT NULL))
);
CREATE INDEX turns_by_thread ON turns(thread_id, time);
CREATE TABLE thread_summaries (
  thread_id TEXT NOT NULL REFERENCES threads(id),
  detail_level TEXT NOT NULL CHECK (detail_level IN ('full','summary','counts')),
  text TEXT NOT NULL, upto_turn TEXT REFERENCES turns(id), time TEXT NOT NULL,
  PRIMARY KEY (thread_id, detail_level)
);
"""
"""Phase 5 (decision 217): a thread's lead may hold a second session for Discord turns below
``full`` (15.8.8), so the one-open-lead rule is per detail level; the transcript (``turns``, a
tree for edit and regenerate, 15.9.8) and the summaries a session wakes from (15.8.2) move in.
"""

_V3_DEVELOPMENT = """
ALTER TABLE work_items ADD COLUMN title TEXT NOT NULL DEFAULT '';
ALTER TABLE ideas ADD COLUMN title TEXT NOT NULL DEFAULT '';
CREATE INDEX stages_by_work_item ON stages(work_item_id, started);
CREATE INDEX gates_by_work_item ON gates(work_item_id, gate);
"""
"""Phase 11 (decision 234): titles for Work's boards, and the lookups the stage machine makes."""

_V4_PIPELINES = """
ALTER TABLE ideas ADD COLUMN summary TEXT NOT NULL DEFAULT '';
ALTER TABLE ideas ADD COLUMN paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0, 1));
ALTER TABLE ideas ADD COLUMN withdrawn INTEGER NOT NULL DEFAULT 0 CHECK (withdrawn IN (0, 1));
ALTER TABLE ideas ADD COLUMN parked_from TEXT;
ALTER TABLE ideas ADD COLUMN experiment_loops INTEGER NOT NULL DEFAULT 0;
ALTER TABLE ideas ADD COLUMN pivots INTEGER NOT NULL DEFAULT 0;
CREATE TABLE idea_events (
  id TEXT PRIMARY KEY, idea_id TEXT NOT NULL REFERENCES ideas(id), action TEXT NOT NULL,
  from_state TEXT, to_state TEXT NOT NULL, owner_ref TEXT, evidence_path TEXT,
  reason TEXT NOT NULL DEFAULT '', at TEXT NOT NULL
);
CREATE INDEX idea_events_by_idea ON idea_events(idea_id, at);
CREATE INDEX gates_by_idea ON gates(idea_id, gate);
CREATE INDEX assumptions_by_idea ON assumptions(idea_id);
CREATE TRIGGER ideas_restricted_local_insert BEFORE INSERT ON ideas
WHEN NEW.data_class = 'restricted' AND NEW.cloud <> 0
BEGIN SELECT RAISE(ABORT, 'a restricted idea runs on local models only'); END;
CREATE TRIGGER ideas_restricted_local_update BEFORE UPDATE ON ideas
WHEN NEW.data_class = 'restricted' AND NEW.cloud <> 0
BEGIN SELECT RAISE(ABORT, 'a restricted idea runs on local models only'); END;
DROP TABLE findings;
CREATE TABLE findings (
  id TEXT PRIMARY KEY, repo TEXT NOT NULL, fingerprint TEXT NOT NULL, title TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '', category TEXT NOT NULL,
  severity INTEGER NOT NULL CHECK (severity BETWEEN 1 AND 5),
  confidence INTEGER NOT NULL CHECK (confidence BETWEEN 1 AND 5),
  blast_radius INTEGER NOT NULL CHECK (blast_radius BETWEEN 1 AND 5),
  effort INTEGER NOT NULL CHECK (effort BETWEEN 1 AND 5),
  evidence_json TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL CHECK (status IN
    ('open','unconfirmed','fix-in-review','fixed','proposed','wont-fix')),
  link TEXT, reason TEXT, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, updated TEXT NOT NULL,
  UNIQUE (repo, fingerprint)
);
"""
"""Phases 12 and 14 (decision 236): the ideas board's columns and the idea decision log (16.2,
16.7 rule 5), restricted ideas held to local models in the database itself (16.9), and the
findings register rebuilt with scored fields (18.7); nothing wrote the version-1 table."""

MIGRATIONS: tuple[str, ...] = (
    (_V1_THREADS + _V1_WORK + _V1_LIVE) % _VOCABULARY,
    _V2_FRONT_DOOR,
    _V3_DEVELOPMENT,
    _V4_PIPELINES,
)
"""Each entry moves the schema up one version; entry 0 creates version 1."""
