---
id: DESIGN-0005
title: "Pivot plan (public copy)"
type: design
status: approved
owner_role: KNW-1
approver: owner
created: 2026-12-17
last_reviewed: 2026-12-17
review_cadence_days: 90
risk_class: R1
work_item: null
supersedes: []
covers: [src/**, scripts/local-coder/**]
data_class: public
---

# Pivot plan: from the v1 platform to the v2 lean build

> Public copy, synced from the project's private spec folder on 2026-12-17. Personal details are left out. Where this text and the code disagree, the code and `docs/STATUS.md` say what is built; this document says what is intended.

Approved 2026-12-17, decision 251. Goes with `build-spec-v2.md`. Approach: **freeze, build the new path, then remove**. Nothing is deleted until its replacement works in the running Brain.

## 1. Keep / refactor / freeze / drop (by module)

| Module (`src/aiplatform/…` unless noted) | Lines (approx.) | Call | Action |
| --- | --- | --- | --- |
| `secrets_broker`, `audit_logger`, `watchdog`, `task_store`, `isolation`, `mount_wrapper`, `egress_proxy`, `docker_api_proxy`, `policy` | ~3,400 | **Keep** | None |
| `approval_gate` | 3,576 | **Keep** | None. Remains the write/external gate |
| `tool_server` | 1,821 | **Keep** | Phase 1: grants come from the persona loader; `browser_relay` stays off |
| `inference` (router, worker, arbiter, ledger, lock) | 3,452 | **Keep + extend** | Phase 1: scrubber sets `pii_clear`; new `burst.py` adapter. `selector/` frozen. `image_jobs` stays off |
| `operations` (scheduler, monitor, finance_ops, heartbeat, prune) | 2,341 | **Keep** | Phase 2: rollup refresh job; brief reads the vault |
| `release` | 1,431 | **Keep** | None (passkey-approved updates) |
| `personal`: reader, intake, corpus_eval, brief*, recurrence, rules, send_path, send_items, bridge, mirror | ~4,000 | **Keep** | Phase 2: brief and recurrence read vault notes |
| `personal`: store/schema internal tables (cases, obligations, assets, projects, leads) | part of ~6,400 | **Refactor** | Phase 2: migrate to vault notes, then read-only, then removed in Phase 3 |
| `personal`: restricted, finance_*, figures, bills, transfers, rent, monthly, holdings, exposure | ~2,400 | **Keep** | Phase 10 work continues only for the Finance rollup |
| `personal/memory.py`, `history/` | ~1,000 | **Keep** | Phase 3: Markdown export |
| `pipeline_engine` (front door, lead loop, stand-in, memory ops) | 2,850 | **Refactor** | Phase 1: lead loop becomes the job runner for `chat/draft/triage/summarize` personas; `work_item_*`, `maintenance_ops` frozen |
| `development` (work items, forge, conformance, docs checks, review requests, lifecycle) | 2,098 | **Freeze → drop** | `slop_check.py` moves into the CI gate (§4.5) and stays; the rest is removed in Phase 3 |
| `ideation` | 1,050 | **Freeze → drop** | Ideas become `type: idea` notes |
| `maintenance/findings.py` | 562 | **Freeze → drop** | Findings become notes in `vault/public/notes/findings/` |
| `src/control_center/backends` | 15,455 | **Refactor** | Remove engine work/maintenance/decisions/directory backends in Phase 3; add vault backend in Phase 2 |
| `src/control_center/web` | 43,976 | **Refactor** | Phase 2: Areas, Capture, Jobs; navigation trimmed (spec v2 §8.1). Phase 3: removed pages deleted |
| `scripts/local-coder` (run.py, task_queue.py) | — | **Keep + extend** | Phase 1: job kinds, `metrics.jsonl` |

Estimate of the change: about 3,700 lines of Python frozen then removed, plus their tests and specs, and roughly a third of the Brain pages. About 80% of the Python stays.

## 2. Steps in order

### Step 1: Freeze (now; reversible)

On the mini (`~/home-ai/queue/control/`):
- `block` every pending or unreviewed Phase 11 task: `hz01a`, `hz01b`, `hz02`–`hz11`, `hz12a`, `hz12b`, `hz13`–`hz15`, and any `fg*-r2`, `wd1`, `op*`, `bw*` still pending or in review. They won't be reviewed.
- Keep `sc1`–`sc6` (slop check moves into the CI gate). Keep `pt1`, `pt2` (approval cards) and any Phase 10 finance tasks.
- No new specs for Phases 11 to 15. `plan.md` section E is marked superseded.
- `build_progress.json`: Phases 11 to 15 set to `frozen`, with a pointer to decision 251.

Undo: `control/<id>.retry`.

### Step 2: Phase 0 measurements (local agent + Claude)

| Task | Who | Spec notes |
| --- | --- | --- |
| m0a: context sweep script (8k, 32k, 64k; decode, prefill, time to first token, peak `mx.get_peak_memory`, with Colima up) | Local agent writes the script; runs on the mini through the queue's host lane or an RC session | Reuse `scripts/hardware-acceptance` probes |
| m0b: OpenCode image variant (pinned digest, no network, config generated) + 5 replay tasks on both CLIs | Claude writes the image diff (security-relevant); local agent runs the tasks | Replay tasks from the build replay suite (v1 §8.9.6 rule 5) |
| m0c: CI wall-time measurement | Queue | Already in queue logs. Just collect them |
| Record | Claude | `docs/work/phase-0b/README.md`, context-cap decision |

### Step 3: Phase 1 glue

| Task | Who | Why that split |
| --- | --- | --- |
| Scrubber interface + ruleset + corpus (≥ 50 cases) | **Claude** (security-critical; adversarial review) | Standing rule |
| Scrubber property tests, corpus expansion | Local agent (~10 tests per spec) | Routine |
| `burst.py` adapter interface, egress allowlist entry, secrets-broker scope, fallback | **Claude** | Outbound data path |
| Burst fallback and refusal tests | Local agent | Routine |
| Persona front-matter schema + loader + tool-server grant check | **Claude** writes interface and grant check; local agent writes the loader body and tests | Grant check is security-critical |
| Convert v1 §14.3 roles into `personas/*.md` | Local agent in batches of ~10 | Mechanical |
| CLI config generation + hash check | Claude interface, local agent body and tests | |
| Queue job kinds + `metrics.jsonl` | Local agent | Routine, `task_queue.py` |

### Step 4: Phase 2 vault and Brain

| Task | Who |
| --- | --- |
| `aivault` service user, `vault-*` groups, socket API with class and grant checks, mount-wrapper entry (spec v2 §7.1) | **Claude** (access control; adversarial review) |
| Vault layout, templates, front-matter subset parser (strict; fuzzed) | Claude interface + parser review (parses outside input); local agent fuzz tests |
| Indexer (FSEvents → `index.sqlite` per class) and `rollup.json` | Local agent, in slices |
| Migration `personal.db` → notes: dry-run report, count check, then write | Claude writes the mapping; local agent writes the exporter and count tests; the Owner taps once to run it for real |
| Brain vault backend (`backends/vault/`), Areas, Capture, Jobs pages, Today rollup | Local agent for components and tests from Claude-written contracts (`contract/` models first) |
| Navigation trim behind a setting (pages hidden, not deleted) | Local agent |
| Personas page and Decisions view (decision 258): contracts, routes and file backends | Claude (reads persona files and timeline exports; class filter) |
| Personas and Decisions page components and tests | Local agent from the contracts |
| In-Brain validation after install | Claude (standing rule) |

### Step 5: Phase 3 tune

Read `metrics.jsonl` and the watchdog. Set per-persona context caps, burst thresholds and queue size. Write the tuning record. Memory export to the vault.

### Step 6: Remove frozen code (end of Phase 3)

One branch: delete `development/` (except `slop_check.py`), `ideation/`, `maintenance/`, `pipeline_engine/work_item_*`, `maintenance_ops.py`, the removed Brain pages and backends, their tests and `test_phase11_interfaces.py` pins, the `personal.db` internal tables. Green CI, install, in-Brain check, merge. Git history keeps everything.

## 3. Usage and time estimate (rough, for planning only)

| Phase | Claude effort | Local agent | Wall time |
| --- | --- | --- | --- |
| Step 1 freeze | < 1 session | — | Same day |
| 0 measure | 1 session | ~10 runs | 1–2 days |
| 1 glue | 3–4 sessions (scrubber, burst, grants are Claude's) | ~25 specs | ~1 week |
| 2 vault + Brain | 3–4 sessions | ~35 specs | 1–2 weeks |
| 3 tune + removal | 1–2 sessions | ~10 specs | ~1 week |

This is untested arithmetic from the project's record (13 of 16 specs merged at first; about 1 Claude review session per 8–10 local branches). Real numbers come from `metrics.jsonl` once Phase 1 lands.

## 4. Risks

| Risk | Control |
| --- | --- |
| Migration loses or duplicates records | Dry run, row-count and hash checks, old tables read-only for one release |
| Vault notes edited outside Brain get malformed front matter | Strict parser reports errors and never rewrites notes. Brain shows the error |
| Freeze leaves half-built Brain pages visible | Navigation trim setting in Phase 2. Until then, page states already show "not built" (decision 250) |
| Burst quietly widens to `internal` | Off by default; per-workspace passkey step-up; zero-retention enforcement and scrubber required; audit row per call; canary |
| Scope creeps back | Glue budget in spec v2 §3.2: new components need a decision row |
