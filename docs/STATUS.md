---
id: REPORT-0002
title: "Build status"
type: report
status: approved
owner_role: KNW-1
approver: owner
created: 2026-12-17
last_reviewed: 2026-12-17
review_cadence_days: 7
risk_class: R1
work_item: null
supersedes: []
covers: [src/**, scripts/**, config/**, personas/**, launchd/**]
data_class: public
---

# Build status

Snapshot as of 2026-12-18 (after the aivault PR); git history shows when each line last changed.

The current state of the build: what is built and installed, what is queued, what is blocked and
what comes next. Every pull request that changes code, config, scripts or personas updates this
file in the same PR (see [How this file stays current](#how-this-file-stays-current)). Git history
is the change log; this file is the snapshot.

Normative scope: [spec/build-spec-v2.md](spec/build-spec-v2.md) (the lean pivot, decision 251).
Order of work: [spec/pivot-plan.md](spec/pivot-plan.md). New here? Start with
[AGENTS.md](../AGENTS.md).

## Where the build is

The platform runs on one Mac mini (M5 Pro, 64 GB). Phases 0 to 5 and 8 of the original (v1) plan
are installed and passing there. On 2026-12-17 the project pivoted to a leaner design
(decision 251): keep the security glue that is built, drop the simulated "company" of pipelines and
gates (old Phases 11 to 15, now frozen), store life and project data as a Markdown vault split by
data class, and slim Brain to a command center. The pivot runs in four phases: 0 measure,
1 glue, 2 vault and Brain, 3 tune and remove frozen code.

| Pivot phase | State | Notes |
| --- | --- | --- |
| Step 1: freeze Phases 11 to 15 | Done | Their queue tasks were cancelled; no new specs. Code stays until Phase 3 removes it |
| 0. Measure | Partly done | 64k context measured in Phase 0a (25.4 GB peak, about 35 s to first token), so coding, reasoning and review run at 64k (PR 166). Still open: the OpenCode vs. mini-swe-agent bake-off and Colima CI wall time (`docs/work/phase-0b/` not written yet) |
| 1. Glue | In progress | Scrubber, burst adapter (off, not wired) and persona loader merged (PR 166); 55 persona files (PR 171); CLI config generation and check, and the draft-job class check (PR 186); scrubber positions fixed for normalized hits (PR 190). Open: CLI config check wired into the runner, scrubber wired into the router, draft/triage/summarize bodies (queued) |
| 2. Vault and Brain | In progress | Vault safe paths and note parser interface (PR 172), index, checklist and front-matter writer (PR 185), rollup, migration and scanner contracts (PR 183); note parser, rollup, migration render, scanner, memory note export, draft-job runner and the Brain Areas, Area, Note and Capture pages on a mock vault (PR 191). Navigation trimmed to the v2 page set (PR 167); Live folded into Jobs as Now running plus per-job step timelines (decision 257, PR 189). Personas page (read-only, from the persona files) and Decisions view (agents' stated reasons from job timelines) restored (decision 258, PR 193). The `aivault` vault service (its own no-network user; the only process that opens vault files; restricted notes never reach Brain; audit line per job op) with install, verify checks and the Brain client, so Areas and Capture are built; the change watcher (wt1). Its install changes launchd and Phase 0/3 scripts, so it needs a desk install. Vault part 2 interfaces are on main as pinned stubs for the queue: restricted notes after a passkey (`VaultService.stepped_up` written: a gate-spent proof opens a 5-minute in-memory grant, ended by the kill switch; Brain forwards `X-Step-Up`), `aivault/client.py`, `tool_server/vault_tools.py` (`notes.*` class rules). Non-code queue jobs: `aivault` lets the Owner's job runner use the job ops for public and internal notes only (restricted refused), and `python -m aiplatform.jobs` is the job entry (pinned stubs). Written and reviewed: the `notes.*` class rules (vt1/vt2), the gate letting `aivault` spend vault view proofs only (gt1) and `aivault` asking the gate for them, failing closed (aw1), locked restricted area cards (uv1), rollups re-rolled on a new day (rl1), container vault mount helper (cm1), note templates, the job runner's model call (jr2) and job kind and persona on Jobs (jq1). The vault client is written (its tests are queued as ac1t). Open: wiring into the tool server and persona grants (queued, gated), container mount rules, the migration run |
| 3. Tune and remove | Not started | Needs `queue/metrics.jsonl` data from Phases 1 and 2 |

## Installed and running on the Mac

- Core services: secrets broker, tamper-evident audit log, watchdog, task store (v1 Phase 1).
- Inference: MLX worker LaunchAgent with Qwen3.6-35B-A3B 4-bit resident; model router; Brain chat
  runs on the local model (v1 Phase 2, decisions 220 and 224).
- Isolation: Colima, no-network containers, tool server and policy engine, egress and Docker API
  proxies (v1 Phase 3).
- Approval gate with passkey step-up, settings with history, passkey-approved updates from Brain
  (v1 Phase 4, decision 225).
- Front door: Brain chat through the pipeline engine. The Discord adapter is deferred.
- Operations: scheduler (as root), monitor, heartbeat, pruning, daily brief at 06:15, monthly
  finance close on the 1st (v1 Phase 8, decision 223; PR 179).
- Restricted finance (v1 Phase 10): restricted store, CSV/OFX import from Brain (decision 255),
  figures, holdings; Finance page is read-only behind the passkey (decision 252, PR 175).
- Local task queue (decision 230): a LaunchAgent runs coding specs in the no-network sandbox with
  two workers and pushes `local/<id>` branches for review. Specs can carry `gates:` so they sit
  in the queue until a condition is met: `done:<id>` (that task reviewed and merged) or a named
  gate opened by writing `queue/gates/<name>` once its condition is checked. A spec is checked when it arrives (`spec_check.py`: valid YAML, real paths) and blocked at once if it can't work; retries carry advice when the agent edited files it may not, and a step-limit failure gets one extra attempt.
- Job timelines (decision 257, PR 189): the runner writes one line per agent step (reason,
  commands, exit status, output excerpt, files changed; never prompts). When the model answers
  with only a tool call, the reason is the end of its thinking (the worker shim passes the
  thinking back as `reasoning_content` and never sends it to the model again). The queue copies a scrubbed
  copy into Brain's export every 10 s and keeps 90 days. Brain's Jobs page has a live "Now running"
  section and a timeline sheet per job. Restricted jobs keep no excerpts and stay out of the export;
  viewing them with a passkey through the root daemon is not built yet.

Every merge is checked in the running Brain after install: the installed version matches `main`,
the feature shows and works, and unbuilt parts are flagged as not built.

## Local queue (as of 2026-12-18 02:30 UTC)

| State | Tasks |
| --- | --- |
| Reviewed in PR 191 | `vn3r`, `vm2`, `vr1t`, `vr2`, `vs1`, `cc1t`, `me1`, `dj1` to `dj3`, `wv1`, `wa1` to `wa6` |
| Waiting for review | `mj1-monthly-job-edges`, `mr1-monthly-render-props` (Finance) |
| Retry after PR 191 | Note templates (`tp1`, needed `parse_note` from this batch); memory export part 2: Claude wrote `export_items`, tests queued as `me2t` |

- **Batched decode (R-64):** `BatchDriver` (`mlx_batch.py`), the engine's `_BatchSteps` reader
  and the benchmark's pure parts are written; `_BatchSteps` by Claude after the mini's split task
  ran out of steps twice. Queued: the engine path behind `--batch-decode` (mb3b), the service
  flags (mb4) and the benchmark runner (bp3a, bp3b). Then the benchmark sets the stream count and
  the queue's worker count (still 2).

Task specs live in `scripts/local-coder/tasks/`.

## Blocked or waiting

- **`aivault` service user, `vault-*` groups and the socket API** (v2 §7.1): Claude-only work with
  an adversarial review; installing it is a step at the Mac. The Brain vault pages and the rollup
  job wait on it.
- **Migration of `personal.db` tables to vault notes**: dry run and count check first, then one
  Owner tap for the real run.
- **Burst endpoints** (open item P-1): none is enabled until the Owner picks one and its budget.
  The parallel burst lane (decision 256) is built only if a week of queue data passes its gate.

## Next

1. Review the five branches waiting for review, then queue the contracts above.
2. CLI config generation and hash check; the OpenCode bake-off (Phase 0).
3. The `aivault` service and socket, then the indexer and rollup job.
4. Brain Areas, Capture and Jobs pages on the vault API; Today becomes the cross-area rollup.
5. The dev factory without Claude (decision 259, spec v2 §9.3) and self-healing checks (decision 262, §9.3.7): stage F1 (local reviewer, mutation gate, red check, R0 integrator), then F2 and F3. Restored items (decisions 260, 261, spec v2 §5.1 and §14): ideation, maintenance, selector, image and video, voice with Atlas, browser relay (off), Wayfinder. Discord is dropped.
   F1 contracts are on main (`scripts/local-coder/mutate.py`, `diffcheck.py`, `verdict.py`, `merge_policy.py`, pinned by `tests/aiplatform/test_factory_contracts.py`); queue tasks mu1-mu4, dc1-dc4, vd1-vd2 and mp1-mp3 write the bodies. Written and reviewed: `verdict.py` and `merge_policy.py` (all), `mutate.changed_lines`/`score`, `diffcheck.parse_diff`/`is_test_file`. Reviewed interface stubs with pinned contracts and queued specs: the integrator (`github_client.py`, `integrator.py`: tasks ig1-ig6; the token and HTTPS transport stay Claude-written), the post-install validator (`validator.py`: vl1-vl3), voice (`src/aiplatform/voice/speech.py`: v1-v2) and Wayfinder search (`src/aiplatform/wayfinder.py`: w1-w2; persona narrowed to platform grants). Media and models plans were sent back for rework.
   The review step's contract is `scripts/local-coder/review_job.py` (tasks rj1-rj3). The rest of the factory and the restored items are planned by the mini itself: planner tasks `pl-*` draft each package's interface stub and task specs into `scripts/local-coder/tasks/drafts/`, Claude reviews the drafts, then they are queued.

## Brain gaps no phase builds yet

Brain flags a page "Partly built" only when a v2 phase or stage still owes it something (Today and
Personal: pivot phase 2; Maintenance: MT1; Search's Guide: W1; Work: dropped, ideas return in I1).
The gaps below are on pages that otherwise work. Neither spec v2 nor the pivot plan schedules
them, so they don't flag their page (`no_phase` in `src/control_center/build.py`); each control
answers "not built, and no phase of the plan builds it yet". Scheduling one moves it out of
`no_phase`.

- Approvals: allowing a recipient from a card; showing a card's stored message.
- System: running a health check, ending pool mode; memory zones, lanes, CPU shares and the
  model-time floor are not measured.
- Services: the service log viewer (v1 R-53).
- Backups: pruning and restore requests from Brain (v1 R-53).
- Security: audit export, signing out a device.
- Settings: setting impact and outcome views, data export.
- Memory: learning from chats, Used memory under a reply.
- Personal (until Areas replaces it): editing or deleting routing rules, the checklist, undo,
  adding, removing or mapping principals.
- Today: alerts (not in the v2 Today rollup).
- Not built and unscheduled: Connections, Recently deleted.

## Open items

From spec v2 §13: P-1 burst endpoint and budget, P-2 contacts store, P-3 memory export format,
P-4 messaging front end (deferred), P-5 local capability envelope (R-60 to R-63).

## How this file stays current

- A pull request that changes `src/`, `scripts/`, `config/`, `personas/` or `launchd/` must also
  change this file. CI's `status doc` job fails the PR otherwise.
- When a PR really changes nothing here (a refactor, a test fix), add a line
  `Status-Unchanged: <reason>` to the message of any commit in the PR, and the check passes.
- Edit only the lines your change affects, so parallel PRs rarely conflict. Don't add a merge
  log or a date line: git history already has both.
- When the private spec changes, the public copy in `docs/spec/` is updated in the same session.
