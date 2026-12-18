---
id: DESIGN-0004
title: "Build specification v2 (public copy)"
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
covers: [src/**, config/**, personas/**]
data_class: public
---

# Home AI Platform: Build Specification v2 (lean pivot)

> Public copy, synced from the project's private spec folder on 2026-12-17. Personal details are left out. Where this text and the code disagree, the code and `docs/STATUS.md` say what is built; this document says what is intended.

Status: approved by the Owner 2026-12-17. Decision 251. Supersedes the scope and architecture of `build-spec.md` (v1). v1 stays in `spec/` as the **reference archive** for the components v2 keeps: where this document says "as v1 §X", that section is still normative for that component. Sections of v1 listed in §11 as superseded are not built further.

Evidence for the choices is the adversarial review in Appendix A (2026-12-16), folded in here under the project rule that reviews live in the spec.

## 1. What the system is

One Mac mini (M5 Pro, 64 GB unified memory, 307 GB/s) that:

1. **Keeps the Owner's life and projects in one place.** Engineering, home and yard, vehicles, family and admin, finances, rental, side projects. They live as plain files the Owner owns. Brain is the command center over them.
2. **Runs 1 or 2 AI jobs at a time on local models.** A job is a persona (a prompt profile plus a tool grant) working on one task: draft, summarize, triage, code, review.
3. **Keeps private data compartmentalized.** Untrusted input never steers an agent that can see private data. Nothing leaves the Mac unless its data class allows it. Writes and external actions wait for the Owner's approval.

Non-goals: a simulated company with leads, employees and stage gates; parity across several front ends; always-on autonomous agents; marketplace plugins or skills.

## 2. Operating assumptions

| Assumption | Consequence |
| --- | --- |
| At most 2 active jobs, run in sequence by the queue | No multi-lead engine, no concurrency arbiter beyond the existing pool modes |
| About 55 personas, loaded on demand | Personas are files: no daemons, no per-persona state beyond memory notes |
| One Owner, one trust boundary for people | Compartments exist for **data**, not users |
| Claude is a paid desk tool used during the build, not a runtime dependency | Everything in §3 runs with Claude unavailable |
| $0 recurring by default | External models: free tier, public data only, off until enabled (§4.4) |

## 3. Architecture

```
Owner (phone / desk) ── Tailscale ──▶ Brain (command center, 127.0.0.1:8406)
                                         │ read rollups, capture, approvals, jobs
                                         ▼
     ┌──────────────── Thin security & routing glue (owned) ────────────────┐
     │ approval gate (passkey/TOTP) · policy engine + tool server (only MCP)│
     │ model router: data class → local | external_free_burst (+ scrubber) │
     │ persona loader (prompt + grant) · job queue · audit log · secrets    │
     └──────┬──────────────────┬────────────────────┬───────────────────────┘
            ▼                  ▼                    ▼
   mlx-lm worker (host,   Colima VM: no-network    Vault (Markdown, by class)
   Metal) resident model  coding sandbox + CI gate  + SQLite: finance ledger,
                          (mini-swe-agent)          audit, queue, gate
            egress proxy: the only path out (burst endpoint, updates, allowlisted fetch)
```

### 3.1 Adopted, off the shelf

| Layer | Tool | Notes |
| --- | --- | --- |
| Inference | **mlx-lm** (MLX worker LaunchAgent, as built in decision 224) | Ollama (now MLX-backed) and LM Studio are not added. Re-check only if mlx-lm stops getting releases or a measured gain shows up (Phase 3). |
| Coding agent | **mini-swe-agent** inside the no-network container (`scripts/local-coder/`) | OpenCode is a Phase 0 bake-off candidate in the same container. A CLI is never installed on the host (§4.6). |
| Containers | **Colima** (as v1 §10.5, §22.11) | Lanes as v1 §8.11.2 |
| Vault viewer (optional) | Any Markdown editor; Obsidian allowed with community plugins **off** | The system never depends on a viewer |
| Search index | SQLite FTS5 (as built for history) | Rebuilt from files; never the source of truth |

**Not adopted: OpenClaw.** It may be added later only as a quarantined messaging compartment under the conditions in the review (§2.2): its own VM and user, loopback gateway with an auth token, sandbox on, no ClawHub or third-party plugins, scoped tokens for `public` and low-risk `internal` data only, egress forced through our proxy, extended-stable pinned and patched within 7 days. Trigger: the Owner asks for a phone-messaging front end.

### 3.2 Owned (the glue budget)

Custom code is limited to these components. Adding a component needs a decision row.

1. Approval gate and step-up (built: v1 §11, decisions 216, 225, 246 to 248)
2. Tool server and policy engine, the only MCP surface (built: v1 §10.4)
3. Model router with data-class rules (built: v1 §9.3), **plus** the scrubber and burst adapter (new, §4.3 and §4.4)
4. Persona loader (new, §6)
5. Job queue and sandbox runner (built: decisions 226, 230)
6. Colima CI verification gate (built as queue re-run checks; formalized in §4.5)
7. Vault service `aivault`: indexer, rollups, class-checked reads and draft writes (new, §7)
8. Brain server and web app (built; slimmed in §8)
9. Ops: secrets broker, audit log, watchdog, scheduler, backups, updates (built: v1 §10.9, §10.10, §12, §13, decision 225)

## 4. Security and routing glue

### 4.1 Data classes and compartments

Classes as v1 §9.1: `restricted`, `internal`, `public`. Each class is a **compartment**: a vault folder, an SQLite file where needed, and a set of tool grants.

| Compartment | Holds | Can be read by | Can leave the Mac |
| --- | --- | --- | --- |
| `restricted` | Finance, investing, taxes, health, rental, credentials, personal documents | Personas with a restricted grant, local model only, no network tools in the same job | Never (no external model, no burst) |
| `internal` | Private notes, projects, calendar, household, career, side business | Personas with an internal grant | Only to an external endpoint the Owner enabled for that workspace, with `zdr: true` and the scrubber clean (§4.4) |
| `public` | The public `home-ai` repo, open-source work, public research | Any persona | Yes, through the burst adapter |
| `untrusted` (inbox) | Email bodies, web pages, clipped articles, uploaded files from outside | **Only the tool-less reader** (v1 §3.4 step 5, built in Phase 9 `personal/reader.py`) | n/a |

Rules:

- A job has exactly one class, set when it's queued, never by a model.
- **Taint:** once a job reads `restricted`, it stays local for the rest of the job (as v1 §9.4).
- A job that reads `untrusted` content gets only the reader's structured output, never the raw text.
- A job never holds both a network-capable tool and a `restricted` grant.

### 4.2 Read/draft vs. write/external gating

| Tier | Examples | Gate |
| --- | --- | --- |
| Read | Search the vault, read notes, run read-only figures | The persona's grant |
| Draft | Write into `vault/<class>/drafts/`, open a `local/<id>` branch, prepare an email draft | The persona's grant; shown in Brain |
| Write (local, reversible) | Change a vault note outside drafts, merge a reviewed branch | Approval card, one tap (TOTP reuse as decision 246) |
| External or irreversible | Send mail or messages, calendar invites, pushes to remote, payments (never supported), loosening a setting | Approval card with passkey step-up, bound to the exact action hash (v1 §11.3) |

Outbound tiers and contact allowlist stay as built (v1 §11.6, decisions 238, 241, 246 to 248).

### 4.3 Secret and PII scrubber (new)

- **Input:** an outgoing prompt bound for the burst adapter.
- **Detectors:** secret patterns (keys, tokens, private keys, connection strings; a pinned ruleset with tests), file paths and environment variables, emails, phones, postal addresses, account and card numbers (Luhn), SSNs, plus names from the Owner's contacts list.
- **Result:** `clear` or `blocked(reasons)`. **Any hit blocks the call and the job runs locally** (fail closed). Redaction is offered only as a logged preview, never applied silently.
- Sets the router's existing `pii_clear` input (rule 5 in `inference/router.py`; today nothing sets it, so cloud is always refused).
- Tests: a corpus of planted secrets and PII in code, logs and prose (≥ 50 cases), plus Hypothesis tests that a planted value is never in an allowed prompt.

### 4.4 `external_free_burst` adapter (new)

Purpose: let low-risk work go to a free external coding model when it's faster or better, with local fallback.

- **Off by default.** It's enabled per workspace with a passkey step-up (v1 §9.2 policies).
- **Allowed data by default: `public` only.** The scrubber must be clean for **every** burst call, `public` included, because public-class code can still hold a stray key. `internal` also needs (a) the workspace policy `allowed` and (b) an endpoint marked zero-retention, with the request sent under zero-retention enforcement (for OpenRouter, `provider.zdr: true`). `restricted` never.
- **Endpoints** are listed in `policy.yaml` under `burst.endpoints` with provider, model, terms URL, the date the terms were last checked, and a `retention` field (`zdr`, `unknown`). An endpoint whose terms are more than 90 days old is treated as `unknown`.
- **Traffic:** through the egress proxy, to listed hosts only. The API key comes from the secrets broker, scoped to that adapter.
- **Fallback:** on refusal, error, rate limit or timeout (default 120 s), the job runs locally. The job record shows which ran.
- **Trust:** burst output gets the same CI gate and review as local output. It never merges on its own.
- **Canary:** weekly, 5 frozen build-replay tasks run on each enabled endpoint. A score more than 10 points under its baseline disables the endpoint and raises a Brain alert.
- **Audit:** time, job, endpoint, class, bytes, content hash, scrubber result (as v1 §9.4).

#### 4.4.1 Parallel burst lane (decision 256)

The adapter above is sequential: a job runs on burst or locally. The **parallel lane** adds cloud slots beside the 2 local workers, because the local model is ~99.8% busy with 2 runs and a 3rd local run only queues (measured 2026-12-05). Burst for speed alone is not a goal: a free endpoint re-sends the whole prompt every step with no cache, while local repeat steps take ~1.9 s.

**Build gate.** The lane is built only if one week of queue data shows ≥ 3 runnable eligible jobs for ≥ 20% of active queue time. Otherwise it stays unbuilt and this section is dormant.

**Eligible jobs (all must hold):**
1. `kind: code`, `data_class: public`, repo `danielnuon/home-ai`, and the spec says `burst: allowed` (default `false`; Claude opts tasks in when writing specs).
2. No file in the spec's `files:` list matches `burst.path_denylist` (default: `src/aiplatform/inference/{scrubber,burst,router}.py`, `src/aiplatform/vault/`, approval-gate code, `scripts/install/`, `.github/`, `policy.yaml`, `pyproject.toml`, lockfiles, `personas/`). These are Claude-only or supply-chain paths.
3. A **pre-flight scrub** of the spec and every listed file (and its tests) is clean. This keeps out tasks whose fixtures look like PII, which would otherwise block mid-run.
4. Preferably a leaf task. Children of a burst task wait for its review instead of chaining on it unreviewed.

**Data boundary.**
- `public` only. `internal` is off for the lane (`burst.internal_allowed: false`): vault text is PII-dense, gains little from parallelism, and free-tier zero retention is a provider claim we can't verify. Revisit in Phase 3. `restricted` never.
- Endpoints with retention `unknown` (which includes "retained or used for training") may serve the lane, since only public data goes out.
- **Every** model call in a run is scrubbed, not only the first: later prompts carry tool output (file contents, test logs, `git log`).
- The sandbox is clean by construction so the fail-closed scrubber doesn't block normal runs: neutral git identity, `HOME=/work`, no host paths, empty environment, no remotes or tokens in `.git/config`.
- Payloads are stateless: plain chat completions with the full history each call; no provider threads, file uploads, hosted tools or memory features.
- One key per provider; extra accounts or keys to stretch free quotas are not allowed.

**Scheduling.**
- `burst.slots` (default 2, max 3) work-steal from the same queue: a slot takes the oldest eligible job only when both local workers are busy or paused for Owner chat and the job has waited ≥ `burst.min_wait_s`. Local workers always pick first.
- Admission also needs: unreviewed `local/*` branches < `burst.review_wip_cap` (Claude review is the bottleneck); the endpoint's requests used today plus the job's step limit ≤ its `rpd`; and a healthy endpoint (breaker closed, terms fresh, canary passing).
- **Endpoint pool:** `burst.endpoints` is ordered; the dispatcher takes the first healthy endpoint with budget. One endpoint per attempt: a run never switches model mid-trajectory.
- **Rate limits:** each endpoint records its published `rpm` and `rpd` (OpenRouter `:free`, checked 2026-12-17: 20 rpm; 50 rpd, or 1,000 rpd after ≥ $10 lifetime credits). The adapter honours `Retry-After`, backs off 2, 4, 8 s, and after `burst.breaker_failures` consecutive 429, 5xx or timeouts opens the endpoint's breaker for `burst.breaker_cooldown_s`. A 404, "model not found" or a changed model id opens it until the Owner re-enables it.
- **Fallback:** `burst.attempts_per_job: 1`. On failure, scrubber block or breaker trip the job returns to the local queue at its original position. No retry on another endpoint.

**Verification.** Same path as local output: Colima gate (§4.5), `local/<id>` branch, Claude review, GitHub CI; never merges on its own. Added for burst:
1. **Diff check:** the patch touches only the spec's `files:` plus new files under `tests/`; denylisted paths, new dependencies, workflow changes and network-call patterns (`socket`, `urllib`, `requests`, `subprocess` with a URL) fail the gate.
2. **Label:** the job's result record carries `lane: burst` and the endpoint; the review list shows it and review is never lighter than for local output.
3. **Model identity:** the response's model id must equal the configured one; a mismatch ends the attempt and opens the breaker.
4. **Rolling quality check:** if an endpoint's gate pass rate over its last 10 jobs is more than `burst.rolling_gap_points` under the local lane's, it is disabled with a Brain alert. The weekly canary above stays.

Not in v1: `internal` jobs on the lane, racing one job on both lanes, switching endpoints mid-run, redaction instead of blocking.

### 4.5 Local verification gate (Colima CI)

Every change from any agent, local or burst, passes in a fresh no-network container before review: the spec's checks, `ruff`, `mypy --strict` where configured, the full `pytest tests/aiplatform tests/control_center` for branches that touch `src/`, and the interface pins (`test_phase11_interfaces.py` pattern). Security, private-data or parser changes also get mutation and Hypothesis checks plus an adversarial review (standing rule, 2026-12-10). GitHub CI stays the final gate on PRs.

### 4.6 CLI and MCP containment

- Coding CLIs exist only in the sandbox image, pinned by digest. No host install, no listening ports, no credentials in the container.
- The tool server is the only MCP server any agent sees. Each CLI's config (permissions, MCP list, model endpoint) is **generated from `policy.yaml`** at job start and its hash recorded. A job refuses to start if the config in the image differs from the generated one.
- New tools or MCP servers need a decision row and a policy entry. There are no marketplace skills or plugins.

### 4.7 Kept as built

Secrets broker (v1 §10.9), audit log (v1 §10.10), egress proxy (v1 §10.5, §10.6), separate macOS service users (v1 §5.3, trimmed in §11), FileVault and recovery (v1 §12.2, §13), passkey-approved updates (decision 225).

## 5. Inference and memory

- **Resident model:** Qwen3.6-35B-A3B 4-bit via mlx-lm serves every family (single-model plan, decision 220). The 27B dense models stay optional mode-S specialists for batch review only.
- **Memory budget:** v1 §8.3 table stands (42 GB pool, 8 GB Colima, 3 GB headroom).
- **Context (measured):** Phase 0a already measured the resident model at 64k: 25.4 GB peak, 55.6 tok/s decode, about 35 s to first token (`docs/work/phase-0a`). So CODE, REASON and REVIEW run at **64k** (PR 166), and a second request above 32k waits for the one long slot. Quality at 64k is checked by re-running the queue tasks that overflowed 32k. The original rule stays for any future model: raise the cap only if Phase 0 measures peak pool memory ≤ 42 GB with Colima running, time to first token ≤ 90 s at 64k [DEFAULT], and the long-context score within 10% of 16k (v1 §8.2 rule). Otherwise stay at 32k. Arithmetic: about 20 KB of KV per token → about 1.3 GB at 64k, so the risk is prefill latency, not memory.
- **One large model at long context at a time.** Two ~20 GB models at 32k measured 43.5 to 48.5 GB (decision 220).
- The selector, difficulty router, video, image and voice families from v1 §8 are **frozen** (not built further). Image jobs (decision 242) stay as built but off.

## 6. Personas

- A persona is a file `personas/<id>.md`: front matter (`id`, `name`, `class_max` (highest data class it may read), `grants` (tool-server tool names), `model_family`, `context_cap`, `burst` (allowed or not)) and a prompt body.
- The **persona loader** validates the front matter against the tool server's catalog, refuses unknown tools, and mints the job's task token with exactly those grants and the job's class (task tokens as built, v1 §10.4).
- The ~55 roles in v1 §14.3 become persona files. Roster, performance tracking, directory, Wayfinder and instruments are dropped.
- A persona's prompt can't widen its grant. Only `policy.yaml` and a reviewed change can.

## 7. Life and project storage

### 7.1 Vault

`/Users/owner/Vault` on the internal SSD (FileVault), in git (local repo, never pushed), and in the existing backups (v1 §13).

```
Vault/
  public/        areas/ projects/ notes/
  internal/      areas/ projects/ notes/ drafts/ captures/
  restricted/    areas/ projects/ notes/ drafts/ documents/
  inbox-untrusted/   (raw email, clips, uploads; reader-only)
  _system/       templates/  index.sqlite (rebuildable)  rollup.json
```

**Access control (file system, not convention).** Agents never read the vault directly.
- Each class folder belongs to a group: `vault-public`, `vault-internal`, `vault-restricted`, mode `2770`. `inbox-untrusted/` belongs to `vault-inbox`. The Owner is in every group.
- A new service user **`aivault`** (no network, in every group) runs the indexer and serves reads and drafts to the tool server over a socket. The tool server checks the job's class and grant, then asks `aivault` for exactly that class. A container job gets only its class folder, mounted read-only through the existing mount wrapper, plus its own `drafts/` read-write.
- Brain (`aiportal`) is in no vault group. It reads rollups and notes through `aivault`, and Capture writes only into `<class>/captures/` through `aivault`. Restricted notes in Brain need the step-up as v1 restricted views (`stepup.restricted_views`).
- Intake (`aitools`) writes only into `inbox-untrusted/`.

**Areas** (default): engineering, home-yard, vehicles, family-admin, finances, rental, health, career, side-projects. The Owner can add more. Each area has a class.

### 7.2 Note front matter (the only schema)

```yaml
type: project | task | note | area | asset | obligation | idea
area: home-yard
status: active | waiting | someday | done | dropped     # projects, tasks
due: 2026-12-20          # optional
next_action: "Call the roofer for a quote"   # optional
repeat: "FREQ=YEARLY;BYMONTH=4"              # obligations (recurrence as built)
lead_days: 14
asset: family-car         # optional link
priority: 1-3            # optional
updated: 2026-12-17T10:00
```

Checklists (`- [ ] item`) in a body are tasks. The indexer reads them with their note's area, class and due date.

### 7.3 Indexer and rollups

- Watches the vault (FSEvents), parses front matter with a strict subset parser (no code execution, no YAML tags), and writes `index.sqlite` with FTS5. Bad front matter is reported in Brain. The note itself is never rewritten.
- `rollup.json`, per area: open projects, tasks due or overdue, waiting items, obligations coming due (by `lead_days`), last activity.
- Each class has its own index file, so a job can only search its own class.

### 7.4 What stays in SQLite

| Store | Why |
| --- | --- |
| `personal-restricted.db`: transactions, holdings, accounts, rent ledger, budgets | Tabular, imported from CSV/OFX, needs exact money arithmetic (Phase 10 as built) |
| `memory.db`, `history.db` | Built and wired (decision 233). Memory gets a Markdown export into `vault/<class>/notes/memory/` in Phase 3. Not migrated now. |
| `gate.db`, `tasks.db` (queue), audit, ledger | System state, not life data |

`personal.db` internal tables (`cases`, `obligations`, `assets`, `projects`, `leads`) **migrate to vault notes** (§10 Phase 2). Then the tables are read-only for one release and removed after it.

## 8. Brain: command center

### 8.1 Pages

| Page | What it becomes |
| --- | --- |
| **Today** | Becomes the cross-area rollup: due and overdue, waiting on others, approvals, running jobs, the brief. The System build widget is removed after the pivot. |
| **Areas** (new; replaces Personal and DomainRecords) | One card per area from `rollup.json`; open an area → its projects and tasks; open a note read-only (rendered Markdown, the safe renderer from PR 154) with an "open in editor" link |
| **Capture** (new; small) | Text, photo or voice note → `vault/<class>/captures/` with the area picked; a triage job can propose filing |
| **Approvals** | As built (decision 247) |
| **Jobs** (LocalAgents renamed) | **Now running** at the top (decision 257): each running job's current step out of its step limit, elapsed time, where it runs (local worker or burst endpoint) with the model id, and its latest actions, updating live. Tapping a running or finished job opens its **timeline**: every step the agent took, in order, with its stated reason, the command or tool call, a capped excerpt of the result, files changed, approvals asked and how they were answered; it streams while the job runs and stays as history after. Below: queue state, history, review list, burst vs. local per job |
| **Chat** | Chat with a chosen persona in a chosen class |
| **Finance** | As built, read-only rollup |
| **System** | Services, Models, Backups, Updates, Security, Settings, ServiceLogs combined under one System section |
| **Personas** (restored read-only, decision 258) | One card per persona file (`personas/<id>.md`, §6): name, profile, highest class, model family, burst and grants; open one to read its prompt. Read-only: a persona changes only by editing its file at the desk. Brain reads the installed release's copy (`/opt/aiplatform/current/src/personas`); a file that fails the loader's checks is listed as unreadable, never shown half-parsed |
| **Decisions** (rebuilt, decision 258) | The agents' stated reasons from job timelines (decision 257), newest first, filterable by job, route and text; each opens its step in the job's timeline. Same export and classes as timelines (`public` and `internal`; `restricted` waits for the step-up path). It replaces the v1 critical-decision log page, which is not restored |

**Removed from navigation (code removed in the cleanup step):** Work, WorkItem, the v1 critical-decision log (the Decisions name now belongs to the view above), Directory, Live (its live view moves into Jobs, decision 257), Maintenance, OfflinePack, Voice, Spend (until burst is on), Library, Docs and DocReader (the vault replaces them), Contacts (until contacts move to the vault), Schedule (folded into System), Setup (folded into System).

### 8.2 Rules kept

Brain's look stays v1 7.12 "Still Water", including Apple-style continuous, concentric corners, margins and spacing (decision 253). Page states follow the wiring (decision 250). Every feature is validated in the running Brain after install (standing rule, 2026-12-10). No mock data on the installed Brain (decision 222).

## 9. Job queue and autonomy

The local queue (decision 230) is the orchestrator: specs in `queue/inbox`, `depends_on`, 2 workers, results as `local/<id>` branches, control files `done|retry|block|cancel|split`. Additions:

- **Job kinds beyond code:** `kind: code | draft | triage | summarize`, each with a persona and a class. Non-code jobs write to `vault/<class>/drafts/` and post a Brain item.
- **Metrics** written per job to `queue/metrics.jsonl`: persona, class, model or endpoint, tokens in and out, wall time, attempts, result, review fixes needed. These feed Phase 3.
- Claude stays a reviewer and spec writer at the desk (standing rule, 2026-12-04). Nothing waits on Claude to keep running.

### 9.1 Burst runtime knobs (`policy.yaml`, decision 256)

| Knob | Default | Notes |
| --- | --- | --- |
| `burst.enabled` | `false` | Passkey step-up to turn on |
| `burst.slots` | 2 | Max 3 (§4.4.1) |
| `burst.min_wait_s` | 300 | A job must wait this long for a local slot first |
| `burst.review_wip_cap` | 6 | Unreviewed `local/*` branches |
| `burst.attempts_per_job` | 1 | Then local, at its original queue position |
| `burst.endpoints[]` | none enabled | Ordered pool: `name, url, model, retention, terms_url, terms_checked, rpm, rpd, enabled` |
| `burst.breaker_failures` / `burst.breaker_cooldown_s` | 3 / 1800 | Per endpoint |
| `burst.request_timeout_s` | 120 | Per call |
| `burst.path_denylist` | as §4.4.1 | Checked at admission and in the diff check |
| `burst.internal_allowed` | `false` | Lane-wide in v1 |
| `burst.canary_drop_points` / `burst.rolling_gap_points` | 10 / 20 | Disable thresholds |
| `burst.terms_max_age_days` | 90 | Then retention counts as `unknown` |

### 9.2 Burst telemetry

Added to `queue/metrics.jsonl` and shown on the Jobs page: `lane` (`local` or `burst`), endpoint, reported model id, requests used, 429 count, breaker opens, scrubber blocks pre-flight and mid-run (by kind), fallbacks and the time they lost, Colima gate pass rate per lane and endpoint, review fixes per lane, Claude review minutes per branch, merged branches per day per lane, minutes with ≥ 3 runnable eligible jobs (the build gate), and local worker idle time. Phase 3 tunes the knobs from these.

## 10. Build phases

| Phase | Scope | Exit criteria |
| --- | --- | --- |
| **0. Measure** | Resident model at 8k, 32k and 64k with Colima at its 8 GB: decode, prefill, time to first token, peak pool memory. mini-swe-agent vs. OpenCode in the sandbox on 5 build-replay tasks. Colima CI wall time for the full suite. Freeze the Phase 11 to 15 queue (pivot plan step 1). | Numbers recorded in `docs/work/phase-0b/README.md`; context cap chosen by the §5 rule; coding CLI chosen (switch only if OpenCode accepts ≥ 1 more task with ≤ equal review fixes) |
| **1. Glue** | Scrubber (§4.3); burst adapter (§4.4) wired to router rule 5, off by default; CLI config generation and hash check (§4.6); persona loader and the persona files (§6); job kinds and metrics (§9); one week of queue measurement for the parallel-lane build gate, then the lane (§4.4.1) only if the gate passes | Scrubber corpus passes 100% and its Hypothesis tests pass; burst refuses `restricted` and `internal`-without-zdr in tests; a job with a tampered CLI config refuses to start; a persona can't call a tool outside its grant (tool-server test); one public job runs on burst and falls back locally when the endpoint is blocked; build-gate number recorded; if the lane is built: a denylisted or pre-flight-dirty task is never admitted, a 429 run opens the breaker and the job returns to its local queue position, and a model-id mismatch ends the attempt (tests) |
| **2. Vault and Brain** | Vault layout and templates; indexer and rollups (§7.3); migration of `personal.db` internal tables to notes (dry run, count check, then real); Brain Today, Areas, Capture, Jobs; navigation trimmed | Migration counts match row for row; a note edited in any editor shows in Brain within 10 s; restricted notes are not searchable from an internal job (test); pages validated in the running Brain |
| **3. Tune** | From `metrics.jsonl` and the watchdog: context caps per persona, residency and specialist use, burst rules, lane knobs (§9.1) and canary thresholds, queue size; memory export to the vault; removal of frozen code (pivot plan step 6) | A written tuning record with before and after numbers; frozen code removed on a branch with green CI and an in-Brain check |

## 11. v1 sections: kept, trimmed, superseded

| v1 | Status in v2 |
| --- | --- |
| 1–2 (how to use, glossary) | Replaced by this document |
| 3 (system at a glance) | Superseded by §1–3 |
| 4 (hardware, accounts) | Kept |
| 5 (host layout) | Kept, trimmed: `aiagent` (Discord) and `aiconnect` stay unused until needed; new user `aivault` and groups `vault-*` (§7.1) |
| 6 (components, interfaces, MCP catalog) | Kept for built components; catalog trimmed to granted tools |
| 7 (Brain and Discord) | 7.1–7.4, 7.9, 7.12, 7.17 kept; the rest superseded by §8; Discord deferred |
| 8 (models) | 8.1–8.5 kept; 8.6–8.11 frozen except 8.9.6 rules 1, 4, 5 (slicing, harness, replay suite) and 8.11.2 lanes |
| 9 (data classes, routing) | Kept, extended by §4 |
| 10 (security) | Kept; 10.8 Discord deferred |
| 11 (approval gate) | Kept; 11.5 voice frozen |
| 12–13 (reliability, backups) | Kept; 12.8 offline library dropped |
| 14 (organization, roster, skills) | Superseded by §6 |
| 15–19 (pipelines A–D, contracts, gates) | **Superseded.** Code frozen, then removed (pivot plan) |
| 20 (personal operations) | Domains become vault areas; reader, intake, brief, recurrence, send path kept; cases and obligations move to the vault |
| 21–23 (stacks, config, data model) | Kept where they describe built components; 23.5 internal tables replaced by §7 |
| 24–25 (build plan, suites) | Replaced by §10; suites kept for built components |
| 26–27 (decisions, sources) | Kept; decisions 251 and 256 added |
| 28 (out of scope) | Plus: OpenClaw core, marketplace skills, multi-front-end parity |

## 12. Decisions 251, 256, 257 and 258 (also in v1 §26)

| 251 | Lean pivot, 2026-12-16/17 (the Owner delegated the call). After an adversarial review (OpenClaw record: 211 advisories by 2026-11, gateway RCE CVE-2026-25593, one trust boundary per gateway, ClawHub infostealers per Unit 42; OpenCode CVE-2026-22812 showing that thin CLIs need containment too), the platform keeps its built security glue and runs on mlx-lm, mini-swe-agent in Colima, a class-split Markdown vault and a slimmed Brain. OpenClaw is not adopted (quarantined messaging lane only on request). Pipelines A–D, the roster and gates G1–G7 are superseded: frozen now, removed in Phase 3. External free models see `public` data only by default; `internal` needs zero-retention enforcement and the scrubber; `restricted` never. | Fits 1–2 sequential jobs and one Owner; keeps everything built for security; stops review cost on unused process | v2 §1–12 |
| 256 | Parallel burst lane, 2026-12-17 (the Owner's 2026-12-12 request; approved on the decision card "Write it as proposed"). Adds up to 2 free-model cloud slots beside the 2 local workers for `public` code jobs only, opted in per spec, behind a path denylist, pre-flight scrub, review-backlog cap, per-endpoint daily budget and breaker, one attempt then local, model-id and diff checks. `internal` stays off for the lane. Built only if a week of queue data shows ≥ 3 runnable eligible jobs ≥ 20% of active time. | Adds capacity where the local model is saturated without sending anything private out; daily caps and Claude review, not the model, limit it | v2 §4.4.1, §9.1, §9.2, Appendix A.8 |
| 257 | Live view of agent work lives in Jobs, 2026-12-17 (the Owner asked to bring Live back, asked whether it belongs in Jobs, and wants to see what the agents are doing and have done in real time). Live stays off the navigation and is deleted in Phase 3. Jobs gains **Now running** and a per-job **timeline**. **What is recorded per step** (by the runner, in `queue/runs/<id>/<attempt>/timeline.jsonl`, appended after each step; today `trajectory.json` is written only at the end): step number, time, the agent's stated reason (the text it writes before its command, at most 1,000 characters), the command or tool call (at most 500), exit status, a result excerpt (head and tail, at most 2,000), and on the job's last step the files changed (from the branch diff, names and line counts). Gate approvals the job asked for are added with their outcome. Prompts (system, task spec and model input) are never recorded. **Export:** the queue copies timelines into its allowlisted Brain export at most every 10 s while a job runs, each field passed through the scrubber, and Brain streams new steps to an open timeline. `public` and `internal` jobs show in full. A `restricted` job's timeline stays out of the export: Brain reads it through the root daemon after a passkey step-up (as Finance, decision 252), and its result excerpts are never kept. Timelines are kept 90 days (Phase 8 pruning). Read-only: Brain cannot steer or stop a job. | The Owner wants to see what agents do and decide, as they do it, without a second page to keep in step; the runner is the only writer, nothing Brain reads can act, and restricted data needs the passkey | v2 §8.1, §9 |
| 258 | Personas page and Decisions view restored, 2026-12-18 (the Owner: "go with your recommendation on the view restores"). Personas comes back as a read-only page built from the persona files; Decisions comes back as a filterable list of agents' stated reasons from job timelines, not the v1 gate decision log. Work items, Maintenance, Voice and the offline pack stay dropped. | Shows who each persona is and what it may touch, and why agents did what they did, with no new state: both read files that already exist | v2 §8.1 |

## 13. Open items

- P-1: Choose the first burst endpoint and record its terms and limits (Phase 1), and the daily-budget source for the parallel lane: free-only (about 1 job a day at 50 rpd) or a one-time ≥ $10 OpenRouter credit (about 1,000 rpd). The credit is a payment, so it is the Owner's call. None is enabled until then.
- P-2: Contacts: SQLite or vault? Decide in Phase 2 after the area pages land.
- P-3: Memory export format to the vault (Phase 3).
- P-4: Discord or messaging front end stays deferred. Revisit with the OpenClaw quarantine conditions if asked.
- P-5: R-60 to R-63 (local capability envelope) carry over unchanged.

## Appendix A. Adversarial review, 2026-12-16 (decision 251)

Draft for the Owner's sign-off, 2026-12-16. Nothing in `spec/build-spec.md` changes until the stack below is approved. After sign-off, this review is folded into the spec as a decision row (the project's rule), and the rewritten spec and pivot plan follow.

Evidence labels: **[V]** checked against a primary source in this review; **[R]** reported by a secondary source and not confirmed; **[A]** arithmetic or inference; **[B]** from this project's own build record.

### A.1. Bottom line

1. **Don't adopt OpenClaw as the runtime or orchestrator.** What it does well (an always-on agent reached through Signal, Telegram, Discord and similar apps, plus a marketplace of skills) is the part you don't need and the part that carries the risk. Its own docs say one gateway is one trust boundary. Your requirement is several compartments on one Mac. To get that, you'd run one gateway per compartment and still wrap each in the egress proxy and approval gate you already have.
2. **The "thin glue" you describe is mostly built already.** The classification router with its five cloud rules, passkey approval gate, egress proxy, no-network Colima coding sandbox and local task queue are merged and installed on the mini (Phases 1 to 5 and 8). *Correction, 2026-12-17:* the PII and secrets detector and any cloud provider adapter are **not** built. The router has the rule (`pii_clear`) but nothing sets it, so cloud stays refused. Both are new work in the pivot's Phase 1. The pivot is not a rebuild. It is a large **scope cut above the glue**: the 5-pipeline "company" with its roles, gates G1 to G7, Discord parity, and most of Phases 11 to 16.
3. **Recommended stack:** mlx-lm (kept) → the existing model router and approval gate (kept, slimmed) → mini-swe-agent in the no-network Colima container as the coding CLI (kept; OpenCode tried in the same container as a bake-off) → a plain Markdown vault, split by data class, as the life and project store → a smaller Brain as the command center.
4. **"Free external models with verified zero retention" mostly can't be verified.** Burst is safe by construction only for data that's already public. Your `home-ai` repo is public, so that covers most of the coding burst you'd use. I recommend public-only by default.

### A.2. OpenClaw: adversarial assessment

### 2.1 What the record shows

| Area | Finding | Label |
| --- | --- | --- |
| Volume | A CVE tracker counted 211 GitHub security advisories by 2026-11-18 (106 high, 1 critical), and 34 project-issued CVEs ([OpenClawCVEs](https://github.com/jgamblin/OpenClawCVEs/)). That's about 10 months of public life. | [V] tracker page |
| Gateway | CVE-2026-25593: an unauthenticated local client could call `config.apply` over the gateway WebSocket and get command execution as the gateway user. CVSS 8.4, fixed in 2026.1.20 ([OpenCVE](https://app.opencve.io/cve/CVE-2026-25593)). CVE-2026-42421: existing WebSocket sessions survived shared-token rotation ([GitLab advisory](https://advisories.gitlab.com/npm/openclaw/CVE-2026-42421/)). | [V] |
| Trust model | "OpenClaw is not a hostile multi-tenant security boundary… One trust boundary per gateway." Agents with the message tool can send across conversations and channel providers by default. Container images bind to an exposed address by default ([docs](https://docs.openclaw.ai/gateway/security)). | [V] docs, 2026-12-16 |
| Exec approvals | Allowlist bypasses keep being patched one at a time. 2026.10.8 and 2026.9.35 both fix "`test -v` operand expansion" in allowlist mode ([releases](https://github.com/openclaw/openclaw/releases)). The May 2026 roadmap added inner-command inspection of `sh -c` wrappers ([summary](https://newclawtimes.com/articles/openclaw-five-point-security-plan-proxyline-fs-safe-clawbhub-150000-instances/)). | [V] releases; [R] roadmap |
| Filesystem | The roadmap itself says `fs-safe` (root-bounded writes) "is not a sandbox." | [R] |
| Egress | Proxyline routes Node traffic through a proxy, but raw sockets, native modules and non-OpenClaw child processes can bypass it. Issue #56349 ("unbypassable outbound policy enforcement") had been open 250+ days as of 2026-12-06 ([digest](https://github.com/duanyytop/agents-radar/issues/4639)). | [R] |
| Skills | Unit 42 (June 2026) found malicious ClawHub skills, including two macOS infostealers (AMOS). One padded its README to about 22 MB and passed ClawScan and VirusTotal ([Unit 42](https://unit42.paloaltonetworks.com/openclaw-ai-supply-chain-risk/)). Trust labels block flagged ClawHub releases, but skills from GitHub or by file copy still install. | [V] Unit 42; [R] trust labels |
| Secrets, defaults | The Register's review of 2.0 (2026-08-31) says Secret Store values aren't encrypted at rest and the sandbox is off by default ([Wikipedia summary](https://en.wikipedia.org/wiki/OpenClaw)). | [R] |
| Long-term line | An "extended-stable" channel exists: 2026.9.35 on 2026-10-27, described as gateway-only and "our current equivalent to LTS". A digest reports 2026.10.35 as of 2026-12-06. | [V] releases; [R] digest |

### 2.2 When OpenClaw is worth it, and when it isn't

**Worth it only if all of these hold:** you want a messaging-app front end (Signal, Telegram or iMessage) or its integrations soon, **and** it runs as one low-trust compartment set up like this:

- In its own Linux VM (Colima profile) under its own user, never on the macOS host and never as the Owner.
- Gateway bound to loopback inside the VM, with an auth token. No Tailscale serve and no port forward. The token is rotated by restarting the gateway, because of CVE-2026-42421.
- Sandbox mode on for every agent. Exec in allowlist mode with a short list. The message tool limited to one channel.
- **No ClawHub and no third-party plugins.** Only bundled skills, pinned by hash. The skills directory is read-only.
- Only scoped, revocable tokens for `public` and low-risk `internal` data. No restricted mounts, no vault mount beyond one inbox folder, no Keychain.
- All VM egress forced through your existing egress proxy with a domain allowlist, enforced at the VM network, not by Proxyline.
- Pinned to extended-stable, patched within 7 days of an advisory, with `openclaw security audit` run after every update.

**It adds more risk and work than it saves** in every other case, including yours as stated: 1 or 2 sequential jobs, personas loaded on demand, Brain as the main UI, Discord deferred. Then the gateway, the channel connectors and the skill system are attack surface with no matching use. You'd also be tracking a project that has shipped roughly 20 advisories a month, on top of your own code.

**Revisit trigger:** a messaging-app front end becomes a priority. Then build the compartment above as an add-on that talks to your gate over a socket. It never becomes the core.

### A.3. Stress test of the "stitch existing tools" plan

Thin doesn't mean safe. OpenCode, a "lean" alternative, had CVE-2026-22812: an unauthenticated local HTTP server that let any local process, or any website through permissive CORS, run shell commands (CVSS 8.8, fixed 1.0.216; [OSV](https://osv.dev/vulnerability/CVE-2026-22812)) [V]. The safety comes from containment and one policy point, whichever CLI you use.

| Failure mode | How it bites | Control (bold = new) |
| --- | --- | --- |
| MCP / tool permission sprawl | Each CLI has its own permission file and MCP list. Grants pile up and nobody sees the total. | The existing tool server stays the **only** MCP server any agent can reach. **Each CLI config is generated from `policy.yaml` and hash-checked at job start, and the job refuses to run on drift.** |
| CLI config and version drift | Auto-updates change defaults (such as OpenCode's HTTP server). | **CLIs live only inside the container image, pinned by digest. No host install. Updates go through the queue like code.** |
| Context-window bloat | 64k context on Qwen3.6-35B-A3B needs about 1.3 GB of KV cache (10 of 40 layers keep KV, about 20 KB per token). **Memory isn't the limit. Prefill latency is.** A dense 27B took 384 s to first token at 64k. Two large models at 32k already measured 43.5 to 48.5 GB, over the 42 GB pool. | [A] from the spec 8.2 figures; [B] decision 220. **New Phase 0 measures 64k prefill and peak memory on the resident model.** Context caps are set per persona. Only one large model at long context. |
| External free-model leakage | Free endpoints are typically paid for with your data. OpenRouter treats an endpoint with an unclear policy as one that "both retains and trains" and keeps separate training settings for free models ([docs](https://openrouter.ai/docs/features/zdr)) [V]. A scrubber misses things (best effort, spec 9.4). | **Burst allowed by default only for `public` data**, where leakage costs nothing. `internal` needs a per-request `zdr: true` endpoint plus your opt-in per workspace. `restricted` never. The class gate is the guarantee. The scrubber is a second line, not the first. |
| Silent quality regressions | Free providers swap, quantize or rate-limit models without notice. | **A burst result is never trusted more than a local one.** It goes through the same Colima CI gate and the same review. A weekly canary on 5 frozen build-replay tasks turns burst off if the score drops. |
| Vault-to-agent exposure | An agent that reads the whole vault reads clipped web pages (injection), and the next tool call can leak private notes. Obsidian community plugins are another supply chain. | **Vault folders by class:** `public/`, `internal/`, `restricted/`, `inbox-untrusted/`. Jobs mount only their class. Untrusted inbox content is read only by the existing tool-less reader. Obsidian is an optional viewer with community plugins off. The vault never depends on it. |
| Persona sprawl (~55) | Tool rights written in a prompt aren't enforced. | A persona is a prompt plus a **tool-grant list the tool server enforces** (this exists today as task tokens). The loader only picks which prompt and grant to use. |
| Glue becomes heavy again | "Thin" glue grows into another platform. | **A hard budget:** glue code is only the router, gate, scrubber, sandbox runner, queue, vault indexer and Brain API. Anything else needs a decision row. |

### A.4. Recommended stack

| Layer | Choice | Status |
| --- | --- | --- |
| Inference | **mlx-lm** MLX worker (LaunchAgent), Qwen3.6-35B-A3B resident. Ollama now runs on MLX too ([Ollama blog](https://registry.ollama.ai/blog/mlx)) but would add a second daemon and API for no measured gain. LM Studio isn't needed. | Keep (measured in Phase 0a) |
| Coding agent | **mini-swe-agent** in the no-network Colima container, via `scripts/local-coder/run.py` and the queue. 13 of 16 specs merged [B]. **OpenCode is tried in the same container** on 5 replay tasks. Switch only if it wins. | Keep, plus bake-off |
| Orchestrator | **The existing local queue** (sequential, `depends_on`), not OpenClaw and not a multi-lead engine | Keep, slim |
| Security glue | Model router plus data classes and taint, approval gate (passkey), egress proxy, secrets broker, audit log, Colima CI gate. **New:** PII and secrets detector, `external_free_burst` adapter (public-only default), CLI config hash check, vault class mounts | Mostly kept |
| Life and project store | **Plain Markdown vault** (Obsidian-compatible, front matter for status, dates, area). SQLite stays only for the restricted finance ledger, audit, queue and approvals. | New, replaces some SQLite stores |
| Command center | **Brain, slimmed:** Today rollup across areas, Areas and Projects (read from the vault), Capture, Approvals, Jobs and System, Chat, Updates | Refactor |
| Front ends | Brain over Tailscale. Discord stays deferred. OpenClaw messaging only on the revisit trigger. | Unchanged |

### A.5. Keep / refactor / drop (first pass, details come in the pivot plan)

| Built | Call | Why |
| --- | --- | --- |
| Phases 1 to 3 (secrets broker, audit, watchdog, task store, isolation, tool server, egress, Docker API proxy) | **Keep** | This is the security glue |
| Phase 2 inference and router; Phase 4 gate, passkeys and updates; Phase 8 operations and scheduler | **Keep**, simplify settings | Glue and ops |
| Local coder and queue (decisions 226, 230) | **Keep** | It's the orchestrator |
| Phase 9 personal (brief, intake and reader, recurrence, send path, memory, history search) | **Refactor**: obligations, memory and notes move to the vault. Reader, intake, brief and send path stay. | Storage pivot |
| Phase 10 restricted finance (store, CSV/OFX import, figures, holdings) | **Keep** in SQLite, shown read-only as a rollup | Tabular, restricted |
| Phase 11 development pipeline (work items, G1 to G7, forge, conformance, docs checks, slop check) | **Drop most.** Keep the Colima CI gate and slop check as queue checks. Work items become vault project notes. | Heavy process for a team of one |
| Phase 12 ideation, 14 maintenance findings, 15 image and browser relay | **Freeze**. Ideas become vault notes. Findings become a vault folder. | Low use |
| Phase 16 outbound send tiers and allowlist | **Keep** (approval gate) | Write/external gating |
| 5 pipelines, roster of employees and instruments, Wayfinder, Discord parity, voice, video, offline pack | **Drop from the spec** (personas stay as on-demand prompt profiles) | Scope |
| Brain web (~44k lines TS) | **Refactor**: keep the shell, design, Approvals, Chat, Updates, Today, Finance and LocalAgents. Remove or hide pipeline, Directory, Decisions, Live, Maintenance and OfflinePack pages. | Right-size |

**Do now, whichever option you pick:** stop queueing new Phase 11 to 15 tasks, and let the running ones finish without review, so the mini doesn't keep making work that's about to be dropped.

### A.6. New phase order (outline; full detail after sign-off)

- **Phase 0: measure.** Resident model at 8k, 32k and 64k (decode, prefill, time to first token, peak memory, with Colima running). Mini-swe-agent vs. OpenCode on 5 replay tasks. Colima CI run time. Burst canary on public tasks.
- **Phase 1: glue.** The `external_free_burst` adapter, CLI config hash check, persona loader (prompt plus grant), vault class mounts, and trimming the router and gate settings to the new scope.
- **Phase 2: vault and Brain.** Vault layout and front matter schema, indexer (SQLite FTS for search only, rebuilt from files), migration of personal.db obligations, memory, ideas and work items into notes, then the slimmed Brain (Today rollup, Areas and Projects, Capture, Approvals, Jobs).
- **Phase 3: telemetry tuning.** Context caps, residency, burst rules and queue sizes set from measured job data.

### A.7. What you're signing off on

1. **No OpenClaw** now. A quarantined OpenClaw messaging compartment only if a phone-messaging front end becomes a priority (2.2).
2. **Scope cut:** drop the 5-pipeline company model and most of Phases 11 to 15 (about 3,700 lines of Python in development, ideation and maintenance, plus their queue specs), and refactor Brain to the command-center pages. This is the biggest change and can't be cheaply reversed once the code is deleted. Deletion would happen on a branch, so git keeps it.
3. **Storage:** Markdown vault becomes the source of truth for life and project data. Restricted finance stays in SQLite.
4. **Burst policy:** external free models get `public` data only by default.
5. **Coding CLI:** keep mini-swe-agent unless OpenCode wins the Phase 0 bake-off.

Not checked in this review: OpenClaw's sandbox, exec-approval and secrets-storage subpages (the main security page was read, but the subpage details weren't fetched); Codex CLI's macOS Seatbelt sandbox with local models (a plausible alternative, not evaluated); current queue contents on the mini.

## Appendix A.8. Adversarial review of the parallel burst lane, 2026-12-17 (decision 256)

Sources checked 2026-12-17: [OpenCode Zen docs](https://opencode.ai/docs/en/zen/) (free models are "for a limited time"; several retain data or use it to improve the model during the free period; no published limits) and [OpenRouter limits](https://openrouter.ai/docs/api/reference/limits.md) (`:free` 20 rpm; 50 rpd under 10 lifetime credits, else 1,000 rpd). A mini-swe-agent job makes roughly 20 to 60 model calls (estimate from the step limit, not measured).

| # | Failure mode | Mitigation in §4.4.1 or why not |
| --- | --- | --- |
| 1 | The lane adds nothing: chains blocked on `depends_on` or review leave < 3 runnable jobs | Build gate: one week of measurement first |
| 2 | Review, not generation, is the bottleneck (weekly cap hit 2026-12-11) | `review_wip_cap`; opt-in favours cheap-to-review tests and docs; review minutes tracked per lane |
| 3 | Daily caps leave the lane nearly empty (50 rpd is about 1 job) | Budget-aware admission; budget source is P-1 |
| 4 | Free models rotate or vanish | Model-id check, 404 opens the breaker until re-enabled, 90-day terms age, weekly canary |
| 5 | Silent quality drop under the same model id | Rolling gate-pass comparison, canary, review-fix rate. Not fully solvable: accepted |
| 6 | Owner identity leaks through tool output (`git log` email, paths, env) | Clean sandbox by construction; every call scrubbed; fail closed |
| 7 | Mid-run scrubber block wastes the run | Pre-flight scrub; one attempt, so the cost is bounded |
| 8 | Poisoned diff (new dependency, network call, CI edit) | No-network container, diff and dependency check, denylist, never auto-merges |
| 9 | Prompt or context copied into diffs | Public data only, nothing secret to leak; review catches junk. No detector in v1 |
| 10 | Rate-limit thrashing | Backoff, per-endpoint breaker, one attempt, budget reserved at admission |
| 11 | Burst slower than local (no cache, ~300k prompt tokens re-sent) | Lane only takes jobs that already waited `min_wait_s`; wall time compared per lane |
| 12 | A bad burst branch poisons a chain | Leaf preference; children wait for review |
| 13 | Fallbacks starve local chains | Job returns to its original position |
| 14 | Glue grows | Fits components 3 and 5 of §3.2; no new component |
| 15 | Provider terms forbid automated use | Recorded per endpoint at P-1; no multi-account quota stretching |
| 16 | Owner comes to rely on vanishing capacity | Lane is optional; queue runs unchanged with it off; Jobs page shows lane per job |
