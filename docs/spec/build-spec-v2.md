---
id: DESIGN-0004
title: "Build specification v2 (public copy)"
type: design
status: approved
owner_role: KNW-1
approver: owner
created: 2026-12-17
last_reviewed: 2026-12-23
review_cadence_days: 90
risk_class: R1
work_item: null
supersedes: []
covers: [src/**, config/**, personas/**]
data_class: public
---

# Home AI Platform: Build Specification v2 (lean pivot)

> Public copy, synced from the project's private spec folder on 2026-12-18. Personal details are left out. Where this text and the code disagree, the code and `docs/STATUS.md` say what is built; this document says what is intended.

Status: approved by the Owner 2026-12-17. Decision 251. Revised 2026-12-18 (decisions 259–262): the dev factory runs without Claude and heals failed checks (§9.3), image and video restored (§5.1), pivot cuts reviewed and Discord dropped (§14). Supersedes the scope and architecture of `build-spec.md` (v1). v1 stays in `spec/` as the **reference archive** for the components v2 keeps: where this document says "as v1 §X", that section is still normative for that component. Sections of v1 listed in §11 as superseded are not built further.

Evidence for the choices is the adversarial review in Appendix A (2026-12-16), folded in here under the project rule that reviews live in the spec.

## 1. What the system is

One Mac mini (M5 Pro, 64 GB unified memory, 307 GB/s) that:

1. **Keeps the Owner's life and projects in one place.** Engineering, home and yard, vehicles, family and admin, finances, rental, side projects. They live as plain files the Owner owns. Brain is the command center over them.
2. **Runs 1 or 2 AI jobs at a time on local models.** A job is a persona (a prompt profile plus a tool grant) working on one task: draft, summarize, triage, code, review.
3. **Keeps private data compartmentalized.** Untrusted input never steers an agent that can see private data. Nothing leaves the Mac unless its data class allows it. Writes and external actions wait for the Owner's approval.

Non-goals: a simulated company with leads, employees and stage gates; parity across several front ends; agents that act without the Owner's approval (Atlas may look and suggest on its own, §15); marketplace plugins or skills.

## 2. Operating assumptions

| Assumption | Consequence |
| --- | --- |
| At most 2 active jobs, run in sequence by the queue | No multi-lead engine, no concurrency arbiter beyond the existing pool modes |
| About 55 personas, loaded on demand | Personas are files: no daemons, no per-persona state beyond memory notes |
| One Owner, one trust boundary for people | Compartments exist for **data**, not users |
| Claude is an optional paid extra, never a dependency of the running system or of its own development | Everything in §3 **and the dev factory (§9.3)** runs with Claude unavailable; Claude adds specs, audits and rescue when it's there (decision 259) |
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
| Write (local, reversible) | Change a vault note outside drafts, merge a reviewed branch | Approval card, one tap (TOTP reuse as decision 246). Atlas's changes also need a working undo (§15.3) |
| External or irreversible | Send mail or messages, calendar invites, pushes to remote, putting a product online (§16.7), payments (never supported), loosening a setting | Approval card with passkey step-up, bound to the exact action hash (v1 §11.3) |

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
- The selector and difficulty router (local tiers) come back, and image, video and voice are restored (decision 261, §5.1, §14).

### 5.1 Local image and video generation (restored, decision 260)

The Owner restored both on 2026-12-18 ("restore both"). Both run **locally only** and **$0**; the v1 cloud video engine (v1 §8.7) stays off and is not built.

- **One media mode.** Image and video jobs run only in a media mode that the pool arbiter grants, as image mode already does (decision 242): jobs queued, pool in mode L, no stop reason (quiet hours for video, Owner chat waiting, critical memory pressure, media drive at its floor, an end-mode record). The resident language model is unloaded for the session; Owner chat answers on the fallback model; the pool always returns to L. A refused switch leaves jobs queued. Media jobs never preempt a coding job: they wait for the queue to have no running code job, so the dev factory (§9.3) keeps priority.
- **Image** (v1 C7, decision 242, as built in `inference/image_jobs.py` with a mock engine): unfrozen. Still to do: the real mflux engine (FLUX.1-schnell 4-bit, about 10 GB), MLX worker wiring, a `media` persona grant for `image.generate`, and a Brain **Media** page (queue, results, delete). Outputs go to `vault/<class>/media/images/` with a note per image (prompt, seed, model, time). Data classes `public` and `internal` only, as decision 242.
- **Video** (v1 §8.7 local engine; never built): `video.generate` with prompt, optional reference image, duration ≤ 5 s, 480p or 720p, seed. Candidates are MLX ports of open video models, such as mlx-video (LTX-2 and Wan 2.x families) and ltx-2-mlx [REPORTED; CHECK on this Mac]. A published M1 Max test took 82 minutes for a 2-second Wan 2.2 clip [REPORTED], so video is an **overnight batch** job (02:00–05:00 by default), at most 1 running, at most 5 queued [DEFAULT].
- **Qualifying video (Phase M0, measured, not assumed):** a candidate qualifies when it renders a 5-second 720p clip inside the overnight window with memory pressure never past warning and the pool returning to L; if none qualifies, 480p and 3 s are tried, and if that also fails, `video.generate` answers "video isn't fast enough on this Mac yet" and the component watch re-tests new releases monthly. Weights live on the media drive; the downloader checks free space first.
- **Safety:** prompts and reference images never leave the Mac; reference images must be `public` or `internal`; any photo of a real person needs the Owner's approval of that image (T3, as v1 §8.7). Generated files keep the model's metadata. The image and video engines run as their own processes with no network (egress proxy has no entry for them).
- **Who builds it:** the dev factory (§9.3), as R1 work items, except the media-mode arbiter change and the tool-server grant, which touch protected paths (R2).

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
| **Today** | Becomes the cross-area rollup: due and overdue, waiting on others, approvals, running jobs (the Live widget, which opens Jobs), the brief. The System build widget is removed after the pivot. |
| **Areas** (new; replaces Personal and DomainRecords) | One card per area from `rollup.json`; open an area → its projects and tasks; open a note read-only (rendered Markdown, the safe renderer from PR 154) with an "open in editor" link |
| **Quick notes** (new; small; called Capture until 2026-12-23) | Text, photo or voice note → `vault/<class>/captures/` with the area picked; a triage job can propose filing |
| **Approvals** | As built (decision 247) |
| **Jobs** (LocalAgents renamed) | **The Live deck** at the top (decisions 125, 257 and 263): total speed, its waveform and each job's agent in orbit. Then **eight numbers** (working, waiting, in review, failed; finished, pass rate, time per job and time left over the last 24 hours), the **working jobs** as cards (title, time, step, who has it and who is next, what the agent last said and its speed), what failed, what just finished, what is next and a 24-hour chart. Everything that looks pressable opens the jobs, job or agent behind it. A waiting job opens to what it waits for and what waits on it. Tapping a running or finished job opens its **timeline**: every step the agent took, in order, with its stated reason, the command or tool call, a capped excerpt of the result, files changed, approvals asked and how they were answered; it streams while the job runs and stays as history after. Ids, model, burst or local and branch sit under Technical details |
| **Chat** | Chat with a chosen persona in a chosen class. An open chat on a phone has the screen to itself: the back arrow, the title and one slim message box (decision 270). What the lead did for a reply is one line that opens into its steps. The list is grouped by time, with pin, rename, archive and delete on each chat (decision 272) |
| **Finance** | As built, read-only rollup |
| **System** | Services, Models, Backups, Updates, Security, Settings, ServiceLogs combined under one System section |
| **Personas** (restored read-only, decision 258) | One card per persona file (`personas/<id>.md`, §6): name, profile, highest class, model family, burst and grants; open one to read its prompt. Read-only: a persona changes only by editing its file at the desk. Brain reads the installed release's copy (`/opt/aiplatform/current/src/personas`); a file that fails the loader's checks is listed as unreadable, never shown half-parsed |
| **Decisions** (rebuilt, decision 258) | The agents' stated reasons from job timelines (decision 257), newest first, filterable by job, route and text; each opens its step in the job's timeline. Same export and classes as timelines (`public` and `internal`; `restricted` waits for the step-up path). It replaces the v1 critical-decision log page, which is not restored |

**Removed from navigation (code removed in the cleanup step):** Work, WorkItem, the v1 critical-decision log (the Decisions name now belongs to the view above), Directory, Live (its page goes; its deck, cards and faces stay in use on Jobs and Today, decisions 257 and 263), OfflinePack, Spend (until burst is on), Library, Docs and DocReader (the vault replaces them), Contacts (until contacts move to the vault), Schedule (folded into System), Setup (folded into System). Maintenance, Models and Voice stay (decision 261, §14).

### 8.2 Rules kept

Brain's look stays v1 7.12 "Still Water", including Apple-style continuous, concentric corners, margins and spacing (decision 253). Page states follow the wiring (decision 250). Every feature is validated in the running Brain after install (standing rule, 2026-12-10). No mock data on the installed Brain (decision 222).

## 9. Job queue and autonomy

The local queue (decision 230) is the orchestrator: specs in `queue/inbox`, `depends_on`, 2 workers, results as `local/<id>` branches, control files `done|retry|block|cancel|split`. Additions:

- **Job kinds beyond code:** `kind: code | draft | triage | summarize`, each with a persona and a class. Non-code jobs write to `vault/<class>/drafts/` and post a Brain item.
- **Metrics** written per job to `queue/metrics.jsonl`: persona, class, model or endpoint, tokens in and out, wall time, attempts, result, review fixes needed. These feed Phase 3.
- The factory in §9.3 plans, tests, builds, reviews, merges and validates without Claude. Claude is an optional lane (§9.3.4).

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

### 9.3 The development factory runs without Claude (decision 259)

**Rule.** The factory takes an Owner's request to a merged, installed and validated change with **no Claude session anywhere in the loop**. Claude (or any other frontier model) is an optional extra: when one is available it can write specs, take parked items and audit merged work, and the factory uses what it adds. When none is available, nothing waits. This restores the v1 design principle (v1 §1.2, §17.20: the platform's agents, not the desk builder, run the development life cycle) that the pivot kept only as one line in §2 and then did not build. Until this section's stages pass, the build still runs the way it does today (Claude writes specs and reviews), and that is recorded as a known gap, not as the design.

**Why a life cycle and not one big step.** The build record (v1 §8.9.6) shows the resident model succeeds on small, well-specified slices and fails on combined "implement and test" tasks, and that its tests share its misreadings (the recurrence that passed its own 24 tests with a 28-day December). So the factory keeps v1's cheapest quality steps, each a separate small job on the local model, and puts the heavy lifting on deterministic checks that don't share the model's blind spots. It drops v1's ceremony (leads, employees, 8 gates, forge, conformance records).

#### 9.3.1 The loop

A **work item** is a folder `queue/work/<wi>/` holding `request.md`, `requirements.md`, `plan.md`, the specs it generated, each job's verdict, and `log.jsonl`. Every step below is an ordinary queue job (§9), so it gets the queue's retries, `depends_on`, gates (PR 199), timelines and metrics.

| # | Step | Who | Output | Passes when |
| --- | --- | --- | --- | --- |
| 1 | **Request** | Owner, in Brain (Jobs → New work or an idea promoted, §14), or a confirmed maintenance finding (§14) | `request.md` | Only Brain, with the Owner's session, or the findings register can create one. Notes from mail or document intake can never become requests |
| 2 | **Requirements** | `planner` persona (REASON, resident model) | `requirements.md`: problem in the Owner's words, Given/When/Then criteria, data class, risk class (below) | Linted (all fields, ≥ 1 testable criterion); **Owner taps Approve** in Brain (batchable; the only Owner step before install). A maintenance R0 item skips this tap: its failing test is the requirement (v1 §18.3) |
| 3 | **Plan and interface** | `planner` | `plan.md` (slices, each ≤ 150 changed lines or ≤ 10 tests, with `depends_on`), one interface spec, one test spec and one code spec per slice, written from `TASK_TEMPLATE.md` | `spec_check` passes every spec (9.3.3); a fresh `reviewer` session checks the plan against the requirements and returns `approve` or a list of findings (2 rework rounds, then park) |
| 4 | **Interface** | `coder` | Stubs, contracts and interface pins (the `_not_written()` + `test_*_interfaces.py` pattern) | Gate checks (§4.5); integrated before any test or code spec of the item runs |
| 5 | **Tests first** | `test-author` persona, fresh session, reads requirements + interface only (never `src/` bodies) | Tests for one slice | Gate checks; **red check**: the tests collect and fail on the stub; the spec's edge-case and property sections are present (v1 §8.9.6 rule 2) |
| 6 | **Code** | `coder` (mini-swe-agent, as built), may not touch test paths | Function bodies for one slice | Gate checks + the slice's tests + full suite + pins |
| 7 | **Verify** | Deterministic | Mutation report, slop report | **Mutation gate**: ≥ 80% of mutants on changed lines killed [DEFAULT] (for a tests-only R0 item: mutants in the functions under test, and the kill rate must rise over the base); slop check has no unruled finding |
| 8 | **Review** | `reviewer` persona, fresh session, sees only the diff, the spec, the requirements and the check results | `verdict.json`: `approve` / `changes` with file-and-line findings, plus probe tests for catalog edges the tests left out | `approve`, and every probe test passes. A failing probe is a blocking finding and its input joins `docs/quality/edge-cases/` |
| 9 | **Integrate** | `integrator` (host, deterministic, not an agent) | GitHub PR from the item's branches, merged | Merge policy (9.3.2) |
| 10 | **Release** | Owner, passkey Install in Brain (decision 225), unchanged | New version | — |
| 11 | **Validate** | `validator` job on the host after install | `validation.json` | Installed commit = main; each page the item touched renders with no console error and the page states match `build.py`; on failure a revert PR is opened and the Owner is alerted |

A `changes` verdict sends the slice back to step 6 with the findings (at most 2 rounds), then into the failure ladder.

**Failure ladder** (v1 §8.9.6 rule 3, kept): retry once with the failure summary → the `planner` splits the slice in two (`replaces:`), each half retried once → the strongest local CODE model that passed its gates, in the next batch window → the burst lane if the item is `public` and the lane is on (§4.4.1) → **parked**. A parked item shows in Brain with the stuck report and four choices: wait for a better model, narrow the scope, send it to the Claude lane, or cancel. Parking never blocks other items.

**Risk class** (set at step 2, checked by `spec_check` against the paths each spec touches; the higher of the two wins):

| Class | Meaning | Merge |
| --- | --- | --- |
| R0 | Tests, docs, comments; no behavior change | Automatic (9.3.2) |
| R1 | Behavior change outside protected paths | Automatic, with the quality brake (9.3.2) |
| R2 | Touches a protected path (9.3.3) | Never automatic: parked for the Owner and an independent review |

R2 is v1's rule kept unchanged (v1 §1.2 rule 5): security-critical components are never changed on the platform's own say-so, before or after the pivot. The factory still drafts R2 changes, so the work isn't lost; they wait for the Owner plus an independent reviewer from another model family (Claude, or another vendor at the desk), exactly as in v1. Nothing else waits for them.

**Tuning after the first working iteration (Owner, 2026-12-22).** The Owner approved two refinements. Both wait until the factory has run one request end to end. (1) Split roles where the judgment differs. The planner becomes an analyst (requirements) and an architect (design and slicing). The reviewer becomes focused passes: a plan critic before code, a correctness reviewer on every task, a design reviewer once per finished feature that looks for duplication, poor fit and slop, and a security reviewer only for private data or outside input. Process scales with the change. Tests or docs get write, checks and one review. A small behavior change gets analyst, a brief design, tests first, code and a correctness review. A new feature or shared interface gets every step. Security code also gets the security review plus the Owner and an independent model. (2) A frontier model (Claude or Codex) rewrites each persona prompt to steer the local model away from the failures seen in queue runs and reviews, starting with the factory personas. The 20-slice comparison and the seeded-defect rate (§9.3.6) decide which roles earn their place.

#### 9.3.2 Integration and the quality brake

- The `integrator` runs on the host as the Owner's LaunchAgent beside the queue. It opens one PR per finished item (or per slice for R0), waits for GitHub's required `ci` check, re-runs `spec_check`'s protected-path check on the PR diff **using `main`'s copy of the list**, and merges by squash through the GitHub API with a fine-grained token scoped to this repository (contents and pull requests only), held by the secrets broker and never visible to a sandbox.
- `main` gets branch protection requiring the `ci` check and a PR (a desk step for the Owner), so no job, including the integrator, can push to `main` directly.
- **Post-merge watch:** if `main`'s CI fails after a factory merge, or the validator fails after an install, the integrator opens a revert PR at once, merges it when its CI passes, and parks the item.
- **Quality brake:** R1 auto-merge turns itself off (R1 then waits for an Owner tap in Brain) when any of these holds over the last 20 R1 merges [DEFAULT]: a revert; an escape found later (a bug traced to the merge by a later fix, a post-merge CI failure, or a Claude-lane audit finding marked `blocking`); or the reviewer's daily seeded-defect check (below) under 70% [DEFAULT]. It turns back on after 10 clean merges with Owner taps. The brake is per repository and shown on the Jobs page with its reason.
- **Seeded-defect check:** once a day, the `reviewer` reviews 3 diffs from `docs/quality/seeded-defects/` (real past bugs, seeded back into merged code) in a fresh session. Its catch rate is the reviewer's measured strength; it is recorded in `metrics.jsonl`.
- **Seeded-defect rate** is taken over the last 30 seeded diffs, not one day's 3, so one bad day doesn't trip the brake and a slow decline does.
- **Escapes are traced deterministically.** When a later fix (from maintenance, the factory or a desk session) lands with a regression test, the integrator runs that test on the factory merge that last touched the fixed lines (`git blame`, within 30 days): fails there and passed nothing new since → an escape against that merge.
- **Revert scope:** the integrator reverts only factory merges made since `main` was last green. If a non-factory merge broke `main`, it alerts and pauses auto-merge instead of reverting someone else's work.
- **Install card honesty:** Brain's Install card lists every factory-merged item in the release with its risk class and says plainly "merged by the local factory; reviewed by the local reviewer only" for items no Claude-lane audit has seen.
- **Public repository:** PR titles and bodies are built from the item's slice titles and criteria passed through the scrubber (§4.3). An `internal` request never puts its requirements text in a PR; the PR links only the item id.
- Rate limit: at most 10 automatic merges a day [DEFAULT]; more wait for the next day.

#### 9.3.3 Deterministic guards (the factory can't grade its own homework)

- **Protected paths** (`config/factory/protected_paths.txt`, itself protected): the R3 list of v1 §15.4 as it applies to v2 (approval gate, tool server and policy engine, secrets broker, audit logger, egress proxy, Docker API proxy, mount wrapper, isolation, `aivault`, scrubber, burst adapter, persona grants, release applier, Control Center auth), plus the factory itself: `scripts/local-coder/`, the integrator and validator, `.github/`, `Makefile`, `policy.yaml`, `personas/`, the interface pin tests, `docs/quality/seeded-defects/`, and this list.
- **`spec_check`** (`scripts/local-coder/spec_check.py`, deterministic, runs on **every** spec when it arrives in the inbox, whoever wrote it; a failing spec is blocked with its problems and spends no attempt): front matter parses; `allowed_paths` is non-empty and contains no protected path (unless the item is R2, which then only parks); `checks` include the gate's mandatory set (ruff, full suite for `src/` changes, pins) and are not weakened from the template; test specs may write only test paths and code specs may not write any; file reads are given as line ranges; the estimated prompt stays under 60% of the context cap (from a token count of the spec plus the files it names).
- **Red check:** a test spec's tests must be collected and fail on the base branch (stub) and must not error at import. A test that passes on a stub tests nothing.
- **No weakening of existing tests:** the diff check refuses, outside R2, any removed or renamed test function, any new `skip`, `xfail` or `pragma: no cover`, and any loosened assertion in a file the spec didn't create (a removed `assert` line counts).
- **Mutation gate:** `scripts/local-coder/mutate.py` (deterministic: comparison, boolean, arithmetic, constant and return-value mutants on changed lines only, each run with a timeout and `python -B`) in the sandbox.
- **Repo map:** `scripts/local-coder/repo_map.py` builds a signature-and-docstring index of the repository (no bodies), capped at 6k tokens per query, so the planner sees structure without reading files. Planner context is the request, the requirements, the repo map slice for the touched packages, the template and `docs/quality/lessons.md`.
- Inputs: work items come from the Owner only (Brain or the vault). The factory never reads GitHub issues, PR comments or web pages as instructions (the repository is public).

#### 9.3.4 Claude as an optional lane

- `queue/claude/` holds what a Claude session, when one runs, may pick up: parked items the Owner sent there, R2 items waiting for the independent review, and an **audit sample** of 1 in 5 automatically merged items [DEFAULT].
- An audit writes `audit.json` (findings with severity). Findings go into the lessons file, the edge-case catalog, the slop catalog and the seeded-defect set, so the local gates get stronger from every Claude session. A `blocking` finding counts as an escape for the brake and becomes a new work item.
- Claude may also write specs or requests directly; they enter the queue at step 3 and pass the same `spec_check`, red check, mutation gate and review. A Claude-written spec gets no exemption.
- Nothing in the loop reads `queue/claude/` to decide whether to proceed.

#### 9.3.5 Cost on this hardware

Reviews run in batches (at least 3 slices, or the nightly window) so the specialist swap happens about once a batch, not per slice. Per slice, the life cycle adds a test job and a review job to today's code job, so model time per slice is about 2.5× today's [ESTIMATE], at 2 workers. The queue is idle much of the time Claude isn't reviewing, so the measured question is merged-and-not-reverted slices per day, not model time per slice. `metrics.jsonl` gains: `work_item`, `step`, `risk_class`, red-check result, mutation score, reviewer verdict and findings count, probe failures, auto-merge or brake, revert, escape, and Claude-lane audit findings.

#### 9.3.6 Stages and exit criteria

| Stage | Adds | Exit |
| --- | --- | --- |
| F1. Local back end | `reviewer` persona and verdict; `mutate.py`; red check; slop check in the gate; `integrator` for R0 only; post-merge revert; seeded-defect set (≥ 15 from the build's real bugs) | 10 R0 items merged by the integrator with no Claude session; a deliberately broken R0 branch is refused; a forced post-merge CI failure produces a merged revert |
| F2. Tests first and R1 | `test-author` persona; test/code spec split enforced by `spec_check`; R1 auto-merge with the quality brake; validator after install | The A/B comparison below finishes; brake trips in a test; validator catches a deliberately broken page and opens the revert |
| F3. Local planner | `planner` persona; requirements and plan steps; `repo_map.py`; Brain "New work" and Approve; parking and its Brain card | **Planner replay:** the planner re-plans 10 past items whose Claude-written specs and merged code are known; its specs must pass `spec_check` and reach the gate at no worse than 80% of the Claude specs' first-pass rate [DEFAULT] (decision 227 doubted local planning; this measures it). Then **72 hours with no Claude session** in which ≥ 5 Owner requests go from request to merged and installed with the validator passing, and the item log shows every step |
| H0. Queue self-repair | `spec_check` at arrival, retries by cause, automatic split and spec repair, the lineage cap (§9.3.7 table) | A spec over the prompt budget is blocked at arrival; a forced step-limit, outside-path and overflow failure each recover with no Claude session; a third failure parks |
| H1. Self-healing | Heal evidence files, triage and one rerun, `healer` persona, heal work items, limits and parking, Updates card shows the failing check (§9.3.7); the applier's evidence export is R2 | A forced CI failure, a forced queue-check failure and a forced install-check failure each go back to green with no Claude session; a flaky check closes as `flaky` after one rerun; a heal that would edit the check is refused |
| F4. Claude lane | `queue/claude/`, audit sampling, feedback into the catalogs | One Claude session's audit findings land in the catalogs and change a later gate result |

**A/B comparison (Owner's question: does the life cycle give better code on this hardware?).** In F2, 20 slices from the backlog are split at random: 10 through the lean path (spec → code → gate) and 10 through the life cycle (tests first → code → mutation → review). A Claude session audits all 20 without being told which path each took, and counts blocking findings, review fixes needed and mutants surviving; `metrics.jsonl` adds model time and wall time. The life cycle stays the default unless it finds no fewer defects than the lean path at more than twice the model time; either way the result is written into this section. If no Claude session is available, the comparison uses the seeded-defect catch rate and 30 days of traced escapes instead, and takes longer.

#### 9.3.7 Self-healing failed checks (decision 262)

The Owner asked on 2026-12-18 for "a pipeline that self heals a failing check", after a Brain install rolled back on a failed check and a Claude thread had to fix it by hand. A failed check now becomes factory work by itself, and the Owner is involved only when healing gets stuck.

**What it watches.** (a) A queue task's checks; (b) GitHub CI on a factory PR or on `main`; (c) the release applier's checks after an install, which already roll back on failure (decision 225); (d) the validator after an install (step 11); (e) the nightly maintenance scans (§14).

**Evidence first.** Every failure is written as `queue/heal/<signature>.json`: the check's name, the command, exit code, the scrubbed head and tail of its output (at most 4,000 characters), the commit, and the time. The signature is a hash of the check name plus the normalized first error line (numbers, paths under `/tmp`, hex ids and times removed), so the same failure seen twice is one case. The applier and the validator write this through the same allowlisted export the Jobs page uses. Brain's Updates card shows the failing check's name and the first error line instead of only "A check failed".

**The loop.**

1. **Triage (deterministic).** Known infrastructure failures (network or package-mirror errors, runner lost, timeouts with no test output; the list is `config/factory/infra_patterns.txt`, protected) get one rerun of only the failed jobs. If the rerun passes, the case closes as `flaky` and a maintenance finding is filed so the flake itself gets fixed later. If it fails again the same way, it is treated as real.
2. **Diagnose.** A `healer` persona (REASON model, fresh session) reads the evidence, the diff that came before the failure (the last merge or the install's changes), and the repo map. It writes `diagnosis.md`: which check, how to reproduce it in the sandbox, the most likely cause, and which files a fix should touch. A reproduction that doesn't fail in the sandbox closes the case as `not reproduced` and alerts the Owner.
3. **Fix through the factory.** The case becomes a work item whose requirement is "this check passes again, and nothing else changes". The red check is the failing check itself: it must fail on the base and pass on the fix. It then runs the usual steps (code, mutation, review, integrate). Maintenance-origin rules apply: an R0 or R1 heal needs no G1 tap.
4. **Back to green.** For CI and queue failures, integrating the fix ends the case. For an install failure, the fixed commit becomes the next release. The install still needs the Owner's passkey (decision 225; the factory can't approve its own install), and Brain's Updates card says "Fixed after the last rollback: <check>".

**What a heal may never do.** Edit the failing check itself, any test it did not add, CI configuration, the infrastructure-pattern list, or any protected path. The diff check (§9.3.3) refuses `skip`, `xfail`, removed tests and removed asserts. A fix that needs a protected path parks as R2 with its diagnosis, so security code keeps its review rule. Reverting the change that caused the failure is always allowed when it was a factory merge (§9.3.2); otherwise the healer proposes the revert as an R1 item.

**Queue-task failures are healed in the queue itself** (the Owner, 2026-12-18: "mitigate these failures before them happening and … self heal a failure and fix and retry automatically before needing intervention"). Prevention comes first: `spec_check` catches bad front matter, missing files and prompts over budget at arrival. After a failed attempt, the queue acts by cause, before any person or Claude is asked:

| Cause | Automatic action |
| --- | --- |
| Step limit | One more attempt with 1.5× steps, with a summary of where the last run stopped |
| Edited a file outside `allowed_paths` | Retry naming the files; if the file is needed and not protected, the `healer` adds it to the spec (a spec repair); if protected, the task parks as R2 |
| No change made | Retry with the last run's final message and the spec's "Do" list restated |
| Check failed | Retry with the failing check's output tail |
| Context overflow, or a second failure of any kind above | The `planner` splits the task in two with `replaces:`, each half checked by `spec_check` |
| Spec error the parser reports | The `healer` repairs the front matter, and `spec_check` must pass before the retry |
| Infrastructure | Back off and retry without spending an attempt (as built) |

A task lineage (the task, its repairs and its split halves) gets at most 2 automatic repairs or splits. After that it parks with its evidence, and the Owner gets one alert. Every automatic action is logged as an event and counted in `metrics.jsonl`. The step-limit, outside-path and arrival-check parts were built first, ahead of the healer, in the pivot build's queue fix (2026-12-18).

**Limits.** At most 3 fix attempts per signature in 48 hours, one in flight per signature, and 5 open heal cases at once [DEFAULT]. A signature that comes back within 7 days of being healed counts as a failed heal. When a limit is hit, the case parks with its evidence, diagnosis and attempts, and the Owner gets one alert with the choices: wait, revert to the last green release, send it to the Claude lane, or ignore the check until a date (a waiver, recorded with its expiry, never allowed for security suites).

**Measured.** `metrics.jsonl` gains per case: signature, source, triage result, attempts, time to green, and whether it parked. The Jobs page shows open heal cases. The healed share and time to green are part of the Phase 3 tuning record.

## 10. Build phases

| Phase | Scope | Exit criteria |
| --- | --- | --- |
| **0. Measure** | Resident model at 8k, 32k and 64k with Colima at its 8 GB: decode, prefill, time to first token, peak pool memory. mini-swe-agent vs. OpenCode in the sandbox on 5 build-replay tasks. Colima CI wall time for the full suite. Freeze the Phase 11 to 15 queue (pivot plan step 1). | Numbers recorded in `docs/work/phase-0b/README.md`; context cap chosen by the §5 rule; coding CLI chosen (switch only if OpenCode accepts ≥ 1 more task with ≤ equal review fixes) |
| **1. Glue** | Scrubber (§4.3); burst adapter (§4.4) wired to router rule 5, off by default; CLI config generation and hash check (§4.6); persona loader and the persona files (§6); job kinds and metrics (§9); one week of queue measurement for the parallel-lane build gate, then the lane (§4.4.1) only if the gate passes | Scrubber corpus passes 100% and its Hypothesis tests pass; burst refuses `restricted` and `internal`-without-zdr in tests; a job with a tampered CLI config refuses to start; a persona can't call a tool outside its grant (tool-server test); one public job runs on burst and falls back locally when the endpoint is blocked; build-gate number recorded; if the lane is built: a denylisted or pre-flight-dirty task is never admitted, a 429 run opens the breaker and the job returns to its local queue position, and a model-id mismatch ends the attempt (tests) |
| **2. Vault and Brain** | Vault layout and templates; indexer and rollups (§7.3); migration of `personal.db` internal tables to notes (dry run, count check, then real); Brain Today, Areas, Capture, Jobs; navigation trimmed | Migration counts match row for row; a note edited in any editor shows in Brain within 10 s; restricted notes are not searchable from an internal job (test); pages validated in the running Brain |
| **F, I, MT, S, M, V, B, W** | The dev factory stages (§9.3.6) and the restored items (§14), in the order §14 gives. F1 starts now, beside Phase 2 | As §9.3.6 and §14 |
| **3. Tune** | From `metrics.jsonl` and the watchdog: context caps per persona, residency and specialist use, burst rules, lane knobs (§9.1) and canary thresholds, queue size; memory export to the vault; removal of frozen code (pivot plan step 6) | A written tuning record with before and after numbers; frozen code removed on a branch with green CI and an in-Brain check |

## 11. v1 sections: kept, trimmed, superseded

| v1 | Status in v2 |
| --- | --- |
| 1–2 (how to use, glossary) | Replaced by this document |
| 3 (system at a glance) | Superseded by §1–3 |
| 4 (hardware, accounts) | Kept |
| 5 (host layout) | Kept, trimmed: `aiagent` is not created (Discord dropped, decision 261); `aiconnect` stays unused until needed; new user `aivault` and groups `vault-*` (§7.1) |
| 6 (components, interfaces, MCP catalog) | Kept for built components; catalog trimmed to granted tools |
| 7 (Brain and Discord) | 7.1–7.4, 7.9, 7.12, 7.17 kept; the rest superseded by §8; Discord **dropped** (decision 261) |
| 8 (models) | 8.1–8.5 kept; 8.6 selector and 8.10 router (local tiers) restored; 8.7 local video engine restored (cloud engine not built); 8.9.6 rules 1–6 and 8.11.2 lanes kept; 8.8, 8.9.1–8.9.5, 8.11.1 frozen |
| 9 (data classes, routing) | Kept, extended by §4 |
| 10 (security) | Kept; 10.8 Discord dropped |
| 11 (approval gate) | Kept; 11.5 Twilio voice approval stays off; 11.5.1 local voice used for Atlas (§14) |
| 12–13 (reliability, backups) | Kept; 12.8 offline library dropped |
| 14 (organization, roster, skills) | Superseded by §6, except 14.8 Wayfinder, restored as a persona (§14) |
| 15–19 (pipelines A–D, contracts, gates) | Replaced by the lean factory (§9.3): 16 ideation and 18 maintenance restored in lean form (§14); 17.6 rules 1–3 and 7, 17.10 ladder, 17.13 same-family controls and 17.20 life cycle kept; work items, forge, conformance, the gate log and G1–G8 stay dropped |
| 20 (personal operations) | Domains become vault areas; reader, intake, brief, recurrence, send path kept; cases and obligations move to the vault |
| 21–23 (stacks, config, data model) | Kept where they describe built components; 23.5 internal tables replaced by §7 |
| 24–25 (build plan, suites) | Replaced by §10; suites kept for built components |
| 26–27 (decisions, sources) | Kept; decisions 251 and 256 added |
| 28 (out of scope) | Plus: OpenClaw core, marketplace skills, Discord, multi-front-end parity |

## 12. Decisions 251, 256–275 (also in v1 §26)

| 251 | Lean pivot, 2026-12-16/17 (the Owner delegated the call). After an adversarial review (OpenClaw record: 211 advisories by 2026-11, gateway RCE CVE-2026-25593, one trust boundary per gateway, ClawHub infostealers per Unit 42; OpenCode CVE-2026-22812 showing that thin CLIs need containment too), the platform keeps its built security glue and runs on mlx-lm, mini-swe-agent in Colima, a class-split Markdown vault and a slimmed Brain. OpenClaw is not adopted (quarantined messaging lane only on request). Pipelines A–D, the roster and gates G1–G7 are superseded: frozen now, removed in Phase 3. External free models see `public` data only by default; `internal` needs zero-retention enforcement and the scrubber; `restricted` never. | Fits 1–2 sequential jobs and one Owner; keeps everything built for security; stops review cost on unused process | v2 §1–12 |
| 256 | Parallel burst lane, 2026-12-17 (the Owner's 2026-12-12 request; approved on the decision card "Write it as proposed"). Adds up to 2 free-model cloud slots beside the 2 local workers for `public` code jobs only, opted in per spec, behind a path denylist, pre-flight scrub, review-backlog cap, per-endpoint daily budget and breaker, one attempt then local, model-id and diff checks. `internal` stays off for the lane. Built only if a week of queue data shows ≥ 3 runnable eligible jobs ≥ 20% of active time. | Adds capacity where the local model is saturated without sending anything private out; daily caps and Claude review, not the model, limit it | v2 §4.4.1, §9.1, §9.2, Appendix A.8 |
| 258 | Personas page and Decisions view restored, 2026-12-18 (the Owner: "go with your recommendation on the view restores"). Personas comes back as a read-only page built from the persona files; Decisions comes back as a filterable list of agents' stated reasons from job timelines, not the v1 gate decision log. Work items, Maintenance, Voice and the offline pack stay dropped. | Shows who each persona is and what it may touch, and why agents did what they did, with no new state: both read files that already exist | v2 §8.1 |
| 257 | Live view of agent work lives in Jobs, 2026-12-17 (the Owner asked to bring Live back, asked whether it belongs in Jobs, and wants to see what the agents are doing and have done in real time). Live stays off the navigation and is deleted in Phase 3. Jobs gains **Now running** and a per-job **timeline**. **What is recorded per step** (by the runner, in `queue/runs/<id>/<attempt>/timeline.jsonl`, appended after each step; today `trajectory.json` is written only at the end): step number, time, the agent's stated reason (the text it writes before its command, at most 1,000 characters), the command or tool call (at most 500), exit status, a result excerpt (head and tail, at most 2,000), and on the job's last step the files changed (from the branch diff, names and line counts). Gate approvals the job asked for are added with their outcome. Prompts (system, task spec and model input) are never recorded. **Export:** the queue copies timelines into its allowlisted Brain export at most every 10 s while a job runs, each field passed through the scrubber, and Brain streams new steps to an open timeline. `public` and `internal` jobs show in full. A `restricted` job's timeline stays out of the export: Brain reads it through the root daemon after a passkey step-up (as Finance, decision 252), and its result excerpts are never kept. Timelines are kept 90 days (Phase 8 pruning). Read-only: Brain cannot steer or stop a job. | The Owner wants to see what agents do and decide, as they do it, without a second page to keep in step; the runner is the only writer, nothing Brain reads can act, and restricted data needs the passkey | v2 §8.1, §9 |
| 259 | The dev factory runs without Claude, 2026-12-18 (the Owner: "one major design of the old one is to be independent from claude… the new design is heavily gated to start and end with claude which i like to have as an option but not as core design"). A lean life cycle inside the queue: requirements and plan by a local planner, Owner approval of requirements, interface first, tests first with a red check, code, mutation and slop gates, a fresh-session local reviewer on a different model family where one qualifies, and a deterministic integrator that merges R0 and R1 after GitHub CI with a quality brake, reverts on breakage, and a validator after install. R2 (protected paths) never merges automatically. Claude is an optional lane for parked items, R2 review and audits. Built in stages F1–F4; an A/B comparison measures whether the life cycle beats the lean path on this hardware | Restores v1's independence principle that the pivot stated but did not build; keeps quality on deterministic checks that don't share the model's blind spots | v2 §2, §9.3, Appendix A.9 |
| 260 | Local image and video generation restored, 2026-12-18 (the Owner: "restore both"). Local only, $0, in a media mode that never preempts coding; image unfrozen on decision 242's queue with the real mflux engine still to wire; video as an overnight batch that must first qualify on this Mac | Owner request; local-only keeps the $0 default and keeps media prompts on the Mac | v2 §5.1 |
| 261 | Pivot cuts reviewed against decision 259, 2026-12-18 (the Owner: "bring back those items you mentioned", "fully drop discord", "bring it back" for Wayfinder). Restored in lean form: ideation, maintenance, the selector, the difficulty router (local tiers), a different-family local reviewer, the lean life cycle, voice with Atlas, the browser relay (off), Wayfinder. Discord is dropped entirely; Brain is the only front end | Each restored item supports running without Claude or was asked for by name; Discord duplicated Brain | v2 §14, §11 |
| 262 | Self-healing failed checks, 2026-12-18 (the Owner: "can we have a pipeline that self heals a failing check", after an install rolled back). Failures from the queue, CI, the applier, the validator and maintenance scans become evidence files; known infrastructure failures get one rerun; real failures are diagnosed by a local `healer` and fixed through the factory with the failing check as the red check; heals may never touch the check, tests, CI or protected paths; 3 attempts per failure in 48 h, then park and alert the Owner. Installs still need the passkey | Closes the loop the rollback opened, without Claude and without letting the factory weaken its own checks | v2 §9.3.7, Appendix A.9 |
| 263 | Jobs redesign and the Live widget, 2026-12-22 (the Owner: Jobs stays for good and needs a full redesign; bring back the old Live design; show high-level numbers at a glance; "any surface that looks like it can be interacted with should be able to"). Jobs opens with the old Live deck on real jobs, then eight numbers, then the lists (§8.1). Today's Live widget returns on the same data and replaces the temporary Jobs widget; a stored layout that showed Jobs shows Live in its place. Every build job wears one agent, **Bedrock** (`eng-0-bedrock`), named for what was there before the system and the other agents; everyday jobs wear Atlas. A job whose class is not `public` or `internal` shows as "Private job" with no title or steps. A speed nobody reported shows as a dash, never zero. Phase 3 deletes the Live page but keeps `LiveDeck`, the avatars and the card styles. | The Owner runs everyday jobs here after the build, so the page leads with what is happening and what needs a look, in plain words | §8.1 |
| 264 | One agent for each queue worker, 2026-12-22 (the Owner: "there can't be two bedrocks working"; "we should have two agent identities"). Amends 263: the queue's first worker is **Bedrock** and its second is **Mantle** (`eng-0-mantle`), the layer under the bedrock. Both have the same grants. The queue records which worker has a job, so an agent keeps its job from start to finish. The Live deck shows each agent once: at work on its job, or asleep. Amended the same day (the Owner: "redline isn't reviewing the queue. it's claude or codex"): the next stop on a build job reads "Cloud reviewer" with a cloud and a magnifying glass, one icon for both, because nothing reports which of them is reviewing. Extended 2026-12-24 for four build jobs at once (the Owner: "Batching on, 4 agents now"): the third worker is **Basalt** (`eng-0-basalt`), the first rock to set, and the fourth is **Magma** (`eng-0-magma`), the melt every rock came from. The deck leaves out a builder whose worker is off. Extended the same day for up to eight at once: **Core**, **Flint**, **Geode** and **Quartz**. Past four working jobs the deck seats everyone on one ring and Jobs lists the jobs as rows. The Owner then chose to add agents one at a time with no fixed ceiling ("let's not limit ourselves to 8"): a worker past the eighth is a plain face with its number, so no identity repeats. | One identity in two places at once is false, and the page exists to say who is doing what | §8.1 |
| 265 | Proactive Atlas, 2026-12-23 (the Owner: "let's get atlas closer to a dot, muse, or duet but it should never do anything without my approval and i should be able to revert any action it's done"). Atlas looks through public and internal notes a few times a day and puts a few suggestions on Today. Looking and suggesting need no approval; every change does, one at a time, bound to the exact text shown. An action kind exists only if its undo is built and tested, and undo has no time limit. Atlas's persona loses its write grants. The dev factory's own merge rules (§9.3) are unchanged. For things that can't be undone (the Owner, same day: "those should require my explicit approval. atlas should only be able to make reversible decisions and actions"), Atlas only prepares them, and each one goes out only on the Owner's passkey approval of the exact content | Gives the useful part of an always-on agent without letting a model change anything alone; stricter than the products it copies, which save drafts or add events without asking | v2 §1, §4.2, §15 |
| 266 | Products from one directive, 2026-12-23 (the Owner: from a single directive, "have it researching, validate, plan, build, deploy, etc with little to no involvement by me. however i should be able to monitor its progress at every stage and be able to steer it"). A product project runs alone inside limits the Owner sets once, in its own folder and repository, with no access to private data. It stops for a passkey before anything goes public, and the Owner opens every account and makes every payment. Each release of a product that is already online needs the passkey too (the Owner chose this over letting small updates go out alone, same day). Real visitors, not a model, decide whether an idea is worth building. Products run on a free host outside the Mac. Built after the first working version and factory stage F3 | Meets the goal while keeping the rule that what can't be undone needs the Owner's explicit approval | v2 §16 |
| 267 | Web lookups for Atlas, 2026-12-24 (the Owner: "why isn't it wired to make web searches? i asked it for the weather and it flat out didn't have any tooling for it"). Atlas gets one read-only tool, `web.lookup`, that works the way Claude and Codex search: up to three searches, up to three pages opened, or a forecast, with numbered sources under the reply. The Owner chose Tavily without an account and asked for every reasonable protection against planted instructions. The search words come from a separate model call that sees only what the Owner typed in that chat, never a note, a result or Atlas's own words. Results are screened by code and go to a reader with no tools; after a lookup, only tools that read are left in the turn. A small daemon with a list of three hosts does the sending. Looking up needs no approval, because it changes nothing | An everyday assistant has to know about today, and this gives it that without a path from private notes to the web | v2 §17 |
| 268 | Atlas has a voice of its own, 2026-12-24 (the Owner: "i don't like its conversation style. it comes off too concise and almost rude. it needs to have a proper persona like its role"). Brain chat takes Atlas's prompt from `personas/po-1-atlas.md`; until then it ignored the file and told every lead to answer "briefly and plainly". The new prompt is based on published practice, not on a generic rule list, and was tried on the resident model before it shipped. The other leads and personas keep theirs until the tuning stage | One place defines how Atlas talks, in chat and in jobs | v2 §18 |
| 269 | Atlas sees and directs the build, 2026-12-24 (the Owner: "atlas should also have more visibility into the state of the build and be able to delegate the current build agents too. claude and codex should still have precedence and need to validate any work directed by atlas"). Atlas reads the real build state in chat. It can propose new work for the coding agents, or stop work sent that way; a proposal is a card, and only the Owner's tap sends it. Such work uses one worker at most, behind Claude's and Codex's, and merges only after one of them approved the exact commit. While both are away it waits. The rest of the factory still runs without either (decision 259) | Gives the Owner one place to ask and to hand out work, without letting a model that reads outside text start or merge anything | v2 §19 |
| 270 | Chat bottom and Atlas's steps, 2026-12-24 (the Owner, on the first pictures: "everything about this feels clunky. the chat box seems cluttered, navbar seems in the way, steer/send seem like it's taking up way too much space"; on the redrawn ones: "perfection"). In an open chat on a phone the tab bar, the status strip, the top search field and Wayfinder step away; the back arrow returns to where the chat was opened, usually the list, where they are. The message box is one pill that grows with its text and has at most one button: Send with words in it, Stop while a reply is being written, else none. A message sent while a reply is being written stops that reply and is answered next. Learning on or off moves into the chat's "…" menu. A reply's tool calls show as one line beside the lead's face; pressing it lists them. The words of a step are written by code from the tool's name and counts, never from what the tool returned. Replaces the phone chat parts of decisions 137, 205 and 244. "Save for after" under such a message holds it instead: the lead goes back to the message before it, and the saved one is sent by itself once that reply has ended. A reply the Owner stops sends nothing; saved messages can be sent now or removed. The "+" menu appears once files can be attached. | The bottom of a chat is for writing, and the Owner sees what an answer rests on without reading a log | §8.1 |
| 271 | One set of quality rules for every role, 2026-12-24 (the Owner: "our persona change for atlas should be the base for all other roles. unbiased, verified, challenged, high quality output", and "do some research at what else we can do to improve our agents output based on their base instructions"). The persona loader adds six short rules to every persona, so a new role can't miss them; the chat leads without a persona file get them too. A draft job is also told it has no tools. The build queue's agent prompt is separate and changes only with measured pass rates (§20) |
| 272 | Chat list, 2026-12-25 (the Owner: "is deleting chats or archiving them in our claude/codex gap close plan"; on the picture: "looks good"). Chats stand under Pinned, Today, This week and Earlier, are found by name, and can be pinned and renamed. Archive hides a chat until it is put back, or until the next message to it. Delete takes it off the list, out of every lead's reach and out of the search at once, and keeps it 30 days with "Put back"; then it is gone for good, without asking again. Deleting it for good earlier takes a hold. A temporary chat is gone 24 hours after it was made, as Brain has always said, unless it is kept. Notes saved from a chat stay in Memory. Only the Owner's taps and the clock can delete a chat: no tool offers it to a model. A chat that belongs to other work can only be archived | A list the Owner can keep tidy, and a promise about temporary chats that is kept | §8.1 |
| 273 | Files in chat, 2026-12-30 (picked by the Owner as "attach files and photos"; the "+" menu was in the picture they called "perfection"). The Owner can attach PDF, text, Markdown and CSV files to a message. They stay on the Mac. A stranger may have written them, so Atlas never sees their words: a model call without tools reads them and code checks what it reports. In a chat with files a reply can only look things up. Photos and scans wait for a model that can see | The most missed part of the message box, without giving a planted instruction anything to use | §21 |
| 274 | Tools compared with the frontier products, 2026-12-31 (the Owner: "let's identify what frontier models have tool access to and try to bridge the gap between our system and that while maintaining our policies. however also identify if it's worth it to modify our policy and if it's worth it, make the revisions as necessary"). Added: the date and the Owner's saved notes in every chat turn, a calculator, a search of past chats, and Node in the coding sandbox so front-end work is checked where it is written. One rule changes: the Owner can let Atlas read a file word for word, and that reply then has no tools at all (§21.5). Calendar and mail reading come next, through the Mac bridge. Left as they are: no plugins or outside tool servers, no control of the Mac's screen, no network for the coding agents, a passkey for each thing that can't be undone | Closes the gaps that cost the Owner most without giving any one model private data, outside text and a way to act at the same time | §22 |
| 275 | Foreman, Custodian and Wayfinder at work, 2026-12-31 (the Owner: "make sure our other main agents like spark, foreman, wayfinder are active as well with a researched and refined persona"; "wayfinder needs to be on for every page and i meant the button in the navbar for it"). The three leads speak from researched personas in chat, with the tools they already had. The Wayfinder button is on every page, an open chat included, and its panel opens with facts about the page that come from code, before any question | A lead with a two-line prompt answered like a stranger, and a guide that waits for a question doesn't help someone who doesn't know what to ask | §23 |
| 276 | Spark at work, with the web, 2026-12-31 (the Owner: "make sure our other main agents like spark, foreman, wayfinder are active as well with a researched and refined persona. spark should also have web access since it's part of ideation and validation. we need to make sure ideation is on too"). Spark speaks from its persona file in chat and may call `web.lookup` there. A written-down idea gets a button, "Check it on the web": what exists already is shown to the Owner and never joins the plan, the note or the request. | Most ideas fail on something that could have been looked up or asked first; a confirmed idea becomes work for coding agents, so a stranger's words must not get into it | §24 |

## 13. Open items

- P-1: Choose the first burst endpoint and record its terms and limits (Phase 1), and the daily-budget source for the parallel lane: free-only (about 1 job a day at 50 rpd) or a one-time ≥ $10 OpenRouter credit (about 1,000 rpd). The credit is a payment, so it is the Owner's call. None is enabled until then.
- P-2: Contacts: SQLite or vault? Decide in Phase 2 after the area pages land.
- P-3: Memory export format to the vault (Phase 3).
- P-4: Discord is dropped (decision 261). A phone-messaging front end other than Brain is out of scope unless the Owner asks again; then the OpenClaw quarantine conditions apply.
- P-6: Desk steps for the integrator (§9.3.2): branch protection on `main` requiring `ci`, and a fine-grained token for this repository (contents and pull requests, plus actions, so a failed check can run once more) stored in the secrets broker. The Owner does both.
- P-7: Which different-family REVIEW model qualifies on this Mac (S1). Until one does, the reviewer runs on a Qwen 27B under the same-family controls.
- P-8: Whether any local video model qualifies (M0).
- P-5: R-60 to R-63 (local capability envelope) carry over unchanged.

## 14. Restored from v1 (decision 261)

On 2026-12-18 the Owner reviewed what the pivot cut against the rule in §9.3 (the system runs without Claude) and restored the items below ("bring back those items you mentioned"; "restore both" for image and video). Each comes back in a lean form that runs through the dev factory and the queue, not as v1's standing organization. The v1 section named is normative for behavior unless the lean form says otherwise. Built code that was frozen is unfrozen, not rewritten.

| Item | v1 | Lean form in v2 | Built today | Phase |
| --- | --- | --- | --- | --- |
| **Development life cycle** (pipelines and roster, lean) | §15–17, §14 | The dev factory (§9.3): planner, test author, coder, reviewer and validator personas as queue jobs, with deterministic gates. No leads, employee roster, gate log or forge | Queue, gates, timelines, slop check | F1–F4 |
| **Ideation** | §16, Phase 12, decision 237 | An idea is a vault note `type: idea`. The `planner` persona frames it on request (problem, assumptions, a test for each, a recommendation); the Owner promotes an idea to a factory request with one tap. **First iteration (2026-12-22):** the Owner writes a loose idea in Brain. The `planner` asks at most three clarifying questions a round, for at most three rounds. The Owner can say "frame it" at any time. It then frames the idea, saves it as an `internal` idea note through `aivault`, and shows the framed version. The Owner either confirms it, which creates `queue/work/<wi>/request.md` (§9.3.1 step 1), or keeps editing. Deeper exploration and scoring wait for tuning. `ideation/ideas.py` keeps its state rules (CAPTURED → FRAMED → EXPLORED need an Owner confirmation) | `ideation/ideas.py` slice 1, frozen | I1 |
| **Maintenance** | §18, Phase 14, decisions 237, 239 | Nightly deterministic scans (§18.4 list, in the `development` lane) write findings to the register; weekly triage by the `reviewer` persona; a confirmed bug becomes an R0 or R1 factory request with its failing test as the requirement (§18.3 M3). Automatic fixes follow §18.5 and the factory's merge policy; R2 paths are excluded (§18.1). The Maintenance page comes back on the register | `maintenance/findings.py`, Maintenance page backend, frozen | MT1 |
| **Model selector** | §8.6 | Runs the build replay suite and the family gates on new local candidates, at most 10% of night GPU time; writes `models.lock`. Its first job: choose the REVIEW model (below) | `inference/selector/` interfaces, frozen | S1 |
| **Difficulty router** | §8.10 | Local tiers only (no cloud): the deterministic rules pick resident vs. a swapped specialist per request. The fitted score model stays deferred until there is data to fit it | Tier columns only | S2 |
| **Local second-opinion reviewer** | §8.9.6, §17.13 | The factory's `reviewer` runs on a swapped specialist, batched, not on the coder's model. The selector prefers a **different model family** from the coder (for example Gemma or GLM, if one passes the REVIEW gates) because a same-family 27B shares the coder's blind spots (decision 227); a Qwen 27B is the fallback under §17.13's same-family controls | Specialist swap exists (mode S) | F1, S1 |
| **Image generation** | C7, decision 242 | §5.1 | Image job queue, mock engine | M1 |
| **Video generation** | §8.7 (local engine only) | §5.1 | Nothing | M0, M2 |
| **Voice with Atlas** | §11.5.1, §20 voice notes | Push-to-talk in Brain chat: speech-to-text on the Mac (Apple SpeechAnalyzer through the Mac bridge, CPU fallback in a `media` container), replies read aloud by Kokoro-82M on CPU. Nothing leaves the Mac. Twilio voice approval calls stay off (they cost money) | Nothing | V1 |
| **Browser relay** | decision 243, §15.4 | Kept off by default with its guard as built; turning it on is a passkey step-up. The relay's guard is a protected path (R2) | Guard, off | B1 |
| **Wayfinder** (platform guide) | §14.8 | Restored (the Owner, 2026-12-18: "bring it back"). A read-only persona over this spec, `docs/STATUS.md`, `INFRASTRUCTURE.md`, the settings reference and live status, in Brain's chat panel, that answers "how does this work / where do I ask for X" and drafts settings changes as approval cards (never applies them). It is the local replacement for asking Claude how the system works | Brain panel on every page, opening with the page's facts (§23) | W1 |

**Technology radar (after the first working iteration).** The Owner asked (2026-12-22) for a recurring research job that keeps the system's models, tools and personas current. Shape: a job on the mini's own scheduler that needs no frontier model. It fetches only an allowlist of sources (model releases, agent tools, dependency advisories, per-role engineering practice) through the egress proxy; the tool-less reader handles every page as untrusted input. It writes a short dated report with sources and at most a few recommendations. Model candidates go to the selector, which must measure them before anything changes; every other item is a suggestion the Owner can promote to a factory request. The job never installs or changes anything. A frontier model may deepen a report when one is available.

**Dropped for good:** Discord (the Owner, 2026-12-18: "fully drop discord"). Brain, on the phone and the desk, is the only front end. The `aiagent` service user, `#channels`, Discord approval paths (v1 §10.8, decision 246(a)) and every "and in Discord" in v1 are not built; approvals happen in Brain only. The offline pack stays dropped.

**Order.** F1 → F2 → F3 come first, because every other item is then built by the factory itself with Claude as an optional reviewer. S1 (choosing the REVIEW model) runs alongside F1 because F1's reviewer needs it. Then MT1 and I1 (they feed the factory its work), M0 (video measurement, overnight, no code), M1, V1, W1, S2, M2, B1. Protected-path parts of each item (tool-server grants, arbiter modes, the relay guard) are R2 and wait for an independent review; the rest does not wait.

## 15. Proactive Atlas (decision 265)

Built after the first working version. It needs chat and jobs that read notes, and the vault's change journal.

### 15.1 What Atlas may do alone

| | Needs approval | Undo |
| --- | --- | --- |
| Read public and internal notes, due dates and the queue's alerts | No | Nothing changes |
| Put a suggestion on Today, or answer in chat | No | Dismiss it |
| Write a draft the Owner asked for in that request | The request is the approval | Yes |
| Change, create, move or complete anything | **Yes, each one** | **Yes, always** |
| Send a message or invite other people (§15.4) | **Yes, each one, with the passkey** | **No**, and the card says so |
| Pay, trade, sign, change credentials | Never offered (`policy.yaml` `never`) | n/a |

There is no "always allow", no rule that approves in advance and no approval by timeout. The scheduled jobs the Owner already has (daily brief, weekly review) keep running; they write reports, not changes.

### 15.2 How a suggestion is made

1. **When:** 06:00 (before the brief), 12:30 and 17:30 [DEFAULT], and later when the Owner taps **Look now**. Each is one job on the local queue (`job: suggest`, class `internal`). A missed run is skipped, not made up. The kill switch, or **Pause Atlas** on the What Atlas did page, stops them.
2. **Code finds candidates.** Fixed rules over the vault index, no model: overdue or due soon; waiting past its date; a project with no next action or no change for 21 days; a quick note not filed; an obligation inside its `lead_days`; and matches for the Owner's **watch list**. Each rule gets a share and the notes take turns, so ones the model passed over don't block others. At most 20 go on.
3. **The model picks and explains.** It gets the candidates' notes, fenced as data, and returns at most 3: a candidate id, one action kind from §15.3, its values and one sentence of why. It never returns a path or a whole note. Code refuses an unknown id, kind, area or date.
4. **The vault service writes the exact change.** The job sends the kind, note, values and reason (`job.suggest`, the queue's account only). `aivault` checks them again, builds the "after" text itself from the note as it is now, and keeps the suggestion in `_system/suggestions/`, which only it can open. So a job can't store a change that differs from what it describes.
5. **Limits:** 3 new per run and 6 open [DEFAULT]. **Not now** hides one for a week. **Don't suggest this** hides that kind for that note until the note changes. A suggestion whose note changed, or older than 14 days, is dropped. A change the Owner undid is not suggested again until its note changes.

The **watch list** is one note the Owner writes (`internal/notes/atlas-watch.md`): one line per thing to look out for, `- words to find: what to tell me`. Code searches for the words before the colon; the model reads the whole line. Atlas may never suggest a change to it, so text in some other note can't widen what Atlas looks for.

The job has no network tool and never reads `restricted` or `inbox-untrusted`. A note can still hold pasted text that tries to steer the model. The most that can do is produce a bad suggestion, which the Owner sees in full before anything happens.

The job replaces the daily quick-note triage draft (ct2, ct3): one list, not two.

### 15.3 Approve and undo

**Action kinds, first version** (all in `aivault`, all on public or internal notes): `note.create`, `note.edit` (front matter values or added lines), `note.file` (move a quick note to its place), `note.done`. There is no delete. **Later**, when the Mac bridge is installed: `reminder.create`, `reminder.edit`, `event.create`, `event.move`, only for the Owner's own reminders and events with no other attendees.

**Rule: no undo, no action of Atlas's.** The list of kinds is code. Each kind names its apply and its undo, and one test walks the list, applies and undoes each, and compares the bytes. A kind without an undo fails that test.

**Approve:**
1. The suggestion shows the note's name, the exact change as before and after, and the reason (plain text, labeled as Atlas's words, links not live). **Approve** and **Not now** are the only answers; editing makes a new suggestion with a new digest.
2. On the tap, Brain asks `aivault` to raise a class R request at the gate (`tool: vault.apply`; args: suggestion id, title and, for every edit, its path and the SHA-256 of the text before and after, so the approval's hash covers every byte and the gate's database keeps no note text). Brain sends the Owner's decision to the gate, as for any card. A suggestion itself never raises a card, so unanswered ones don't fill Approvals.
3. `aivault` collects and spends the token after the gate's 8-second hold. It then checks that the note still equals "before", and commits it through the change journal (`aivault/changes.py`, `commit`, with actor `atlas`), which records the change before it writes the note. A changed note, a spent or lapsed token, an unreachable gate or a failed journal write means nothing is written, and Brain says so.

The gate gains `request_approval`, `collect` and `redeem` for `aivault`, limited to `vault.apply`, which `aitools` may not request. These requests are never held for quiet hours, because the Owner has just tapped. No model, job or tool-server identity can raise, approve, apply or undo: those operations answer Brain's account only.

**Undo:** the vault's change journal keeps every change with its full text before and after. Records stay until the Owner clears them. Brain lists what Atlas did, newest first, and each has **Undo**. Undo puts the old text back when the note still equals "after"; if it was edited since, Atlas changes nothing and shows both versions so the Owner can choose. When Atlas changed the same note more than once, undo runs newest first, and an older change names the later one that blocks it. An undo is a change too, so it can be undone. One action id joins the suggestion, the approval, the journal record and the audit line, which holds digests and never note text. For reminders and events the same list holds the item before and after, and undo makes the same check against the Mac.

### 15.4 What can't be undone

Atlas itself takes only reversible actions. A sent message or an invitation to other people can't be taken back, so Atlas can only prepare one. Sending is a separate step that Atlas can't start:

- The card is marked **Can't be undone** and shows the exact text, every recipient and the sending account.
- It needs the Owner's passkey every time: class C at the gate, bound to the exact content. No code reuse, no batch, no rule that covers the next one.
- The existing send path sends the stored copy (`personal/send_path.py`), once. What Atlas did lists it as sent, without an Undo button.
- `mail.send` stays off until the Mac's mail sender is built and reviewed. Until then the Owner copies the text and sends it.

Payments, trades, signing and credential changes are never offered, with or without approval.

### 15.5 Existing paths this rule closes

- `personas/po-1-atlas.md` no longer grants tools that change something (done with this decision). The policy engine allows `calendar.upsert_own`, `reminder.schedule` and `records.write` without the gate for any persona that holds them; no persona may be wired to them for Atlas's work without §15.3.
- In chat, Atlas can close its own conversation thread (`work.propose_resolution`). It becomes a **Close this chat** button.
- Filing (fc2, fc3) gets the journal, so the Owner's own filing can be undone too.
- Memory: the Owner saves or accepts each item already. Nothing changes.

### 15.6 Build order and check

1. The vault's change journal and undo. 2. `job.suggest`, the suggestion store and its limits. 3. The candidate rules, then the model step. 4. The gate operations and `vault.apply`. 5. Brain: suggestions on Today and **What Atlas did**, from pictures the Owner has seen. 6. The daily brief names the open suggestions. 7. Suggestions from chat. 8. Reminders and events. 9. Sending with the passkey (§15.4).

Steps 1, 2 and 4 are protected paths and get a full frontier review. Measured from the first day: suggestions shown, approved, dismissed and undone. If fewer than 1 in 5 are approved over two weeks [DEFAULT], Atlas looks once a day until its rules are fixed.

## 16. Products from one directive (decision 266)

The Owner's goal (2026-12-23): give one directive, such as "build something cool that I can monetize with little to no overhead as a SaaS or similar", and have the system research, validate, plan, build and deploy it "with little to no involvement by me", while the Owner can watch every stage and steer it.

Built after the first working version, and after the factory has taken one ordinary request to merged and installed without a frontier model (§9.3.6, F3). Nothing here is queued before that.

### 16.1 What to expect

- **Building is the part this system can learn to do alone. Finding customers is not.** In a December 2026 test, three frontier models ran 15 small businesses with $1,000 each, ads and payments included. All 15 lost money, and 12 sales came to $825.91 ([report](https://officechai.com/ai/no-ai-model-could-turn-a-profit-on-andon-labs-make-me-a-million-bench-where-fable-5-2-gpt-6-2-astra-gemini-4-neon-ran-real-businesses/)). Our local model is weaker than those, and it starts with no ad budget. Most products will be stopped, so the design makes stopping early cheap.
- **What local models can do for research:** find competitors, prices and public complaints, quote them with their source, compare options and estimate running costs. Code checks that every quote is on the page it cites.
- **What they can't do:** know whether anyone will pay. Simulated customers don't settle it either: a 2026 study found such panels need real human answers before they can be trusted ([paper](https://arxiv.org/pdf/2609.13148)). An answer from a model counts as a guess (E0 in v1 §16.4). Only what real visitors do counts as evidence of demand.

### 16.2 The stages, and who acts

| # | Stage | Runs alone | Stops for the Owner |
| --- | --- | --- | --- |
| 1 | **Start** | | Writes the directive and sets the limits (16.3). One tap |
| 2 | **Research** | Searches, reads, collects quotes with sources, lists 5 to 8 ideas | |
| 3 | **Pick** | Scores the ideas by fixed rules, picks one, records why and what it passed over | |
| 4 | **Test page** | Writes one page: what it does, the price, a button | Makes the empty site and its token in the hosting account; **passkey** to put the page online |
| 5 | **See if anyone wants it** | Counts visits and taps for up to 21 days against a bar fixed before the page went up | Shares the link, if they want visitors sooner |
| 6 | **Plan and build** | The factory's loop (§9.3.1) in the product's own repository. The start approval stands in for the requirements tap | |
| 7 | **Launch** | Prepares the release, the texts and a checklist | Opens the payment account; **passkey** to launch |
| 8 | **Run and measure** | Checks that it's up, counts, writes a Monday report, drafts fixes and improvements | **Passkey** for each release; decides on stopping |

So a product that goes all the way needs one tap, a short hosting step, two passkey approvals, a payment account (once, for all products), and then one approval per release. The Owner may choose at the start to skip stages 4 and 5; the launch card then says that nobody has shown interest yet.

**The rule behind the table.** Work that stays on the Mac and can be thrown away runs alone. Anything the public can see, anything that costs money, any account, any contract and any message to a person waits for the Owner. Taking a page down doesn't undo that people saw it, so going public counts as something that can't be undone.

**How this differs from Atlas (§15).** Atlas works on the Owner's own notes, calendar and mail, so each change needs approval. A product project never touches those. It works on its own files in its own folder, inside limits the Owner approved, so its steps there don't ask. Both follow the same rule for what can't be undone: the Owner's passkey, on the exact content, each time.

**Passing the test.** Default bar: at least 200 visitors, and at least 10 of the first 200 tap the button [DEFAULT]. Fewer than 200 visitors in 21 days is **unknown**, never a pass or a fail, and the Owner picks: keep waiting, build anyway, or stop. A tap is weak evidence, since it's free and bots do it too, and the page says so beside the number.

### 16.3 Limits set at the start

| Limit | Default | Enforced by |
| --- | --- | --- |
| Running cost | $0 a month | The hosting account has no payment card, and the release check refuses a paid service. No agent can pay for anything, whatever this says; a higher number only lets it propose something the Owner would buy |
| Time to a test page | 14 days | The project pauses and reports |
| Share of the Mac | Only when no other job waits, one worker | Queue priority |
| Projects | 1 being built, 3 online | Code |
| Searches and pages | 100 searches and 300 pages a project | Code |
| Never build | Health, legal or money advice; anything for children; gambling or adult content; anything that stores sensitive details, hosts what strangers post, scrapes other sites, sends messages for people, or needs a license | The planner checks at stages 3 and 6, and a fresh reviewer session checks again. This is a judgment by a model, so the go-public card shows it for the Owner's own check |

A first product is also **small by rule**: no user accounts, no stored personal details, no AI calls that cost money, nothing that needs the Mac to be on.

### 16.4 Watching and steering

Brain gets a **Products** page (the Owner approved its pictures on 2026-12-23). One product shows its stages, what it's doing now, whether it needs anything, and **What it decided**: each choice with the reason, what was passed over and the sources.

| The Owner does | What happens |
| --- | --- |
| **Pause** | No new job starts. The running one finishes, or is stopped with **Stop it now**. It stays paused until the Owner resumes it. What is online stays online, and the page says so |
| **Change its direction** (a sentence) | New work holds. The planner shows what it keeps, redoes and drops; it goes on once the Owner taps **Looks right**. The sentence becomes a standing rule of that product, quoted in every later job |
| **Use this instead**, on a decision | Goes back to that stage with the Owner's choice. Later work is set aside, not deleted |
| **Go back to this stage** | The same, without a new choice |
| **Stop this product** | Cancels its jobs, offers to take it offline and keeps the folder |
| **Take it offline** | Runs at once, with fixed code and no model: replaces the product with a page that says it's offline |

A change of direction can't loosen a limit; the limits have their own control. Steering is accepted only from Brain with the Owner's session. Text from the web, visitors or customers never steers.

The Owner hears from a project only when it needs something, when a test ends, when something online breaks, and in the Monday report. Everything else is on the page.

**State.** `queue/products/<id>/`: `product.json` (versioned: limits, stage, paused, standing rules), `decisions.jsonl`, `sources/`, `releases/`, `numbers.jsonl`. Code works out the next step from these files, as for work items, so a restart loses nothing. The model proposes content; it never moves a stage.

### 16.5 Research without letting the web in

`web.research` is only a name in the policy today; nothing implements it (§17 adds a smaller tool for chat). It becomes a host service with two operations:

- **search:** one provider behind one adapter. The queries come from the project folder, which holds nothing private. The Owner opens the account. A free plan of about 1,000 searches a month, with no card, is enough for several projects ([comparison](https://www.firecrawl.dev/blog/best-free-web-search-apis); free plans change often, so the choice is made when this is built).
- **fetch:** public pages that a search returned, or one link away on the same site, through the egress proxy. Text only, with size and time caps, no private addresses, no sign-in, and `robots.txt` respected.

Each page goes to the tool-less reader (§4.1), which returns fixed fields: product, price, complaint, quote, address. Code drops a quote that isn't on the page. The planner sees those fields and never the page. A page can still lie, so one source never decides anything alone: a claim used for the pick needs two sites.

A product project has its own compartment. Its jobs hold no vault grant and can't read `internal` or `restricted` data, memory, mail or chats. Its files count as `internal` for what may leave the Mac, so the burst lane stays off for it.

### 16.6 Where a product lives

**Source.** Each product has its own Git repository on the Mac, `products/<id>.git`, never inside `home-ai`. The factory gets a repository setting (today `REPO` in `task_queue.py` is one fixed path) with the checks, protected paths and merge rules kept per repository. For a product, the same gates run in a fresh sandbox and the integrator merges on their result; no GitHub check stands behind them. That is weaker than for `home-ai`, and acceptable because a merge puts nothing online. The nightly backup covers the folder. A private GitHub copy is optional.

**Starter.** Every product starts from one template: TypeScript on Cloudflare Workers with static pages, D1 only if it must keep something, tests, and the pages every product needs (about, privacy, terms, contact). One stack, because the local model does best on small jobs in a layout it has seen. It needs a second sandbox image with Node and the template's packages built in. A product may not add a package; the Owner can add one to the template.

**Hosting.** Cloudflare Workers, free plan, in an account used only for products. Reasons:

- The free plan allows 100,000 requests a day and 100 Workers in an account, and past the limit it returns an error rather than a bill, with the route set to fail closed ([limits](https://developers.cloudflare.com/workers/platform/limits/index.md)). It allows 10 ms of processing per request, so heavy work runs in the visitor's browser.
- A token can be limited to one Worker and can't delete it ([permissions](https://developers.cloudflare.com/changelog/post/2026-09-15-granular-worker-permissions/)).
- Going back to an earlier release is one call. It doesn't restore stored data ([rollback](https://developers.cloudflare.com/workers/versions-and-deployments/rollbacks/index.md)), so a release may add to a database and never remove from it.
- Vercel's free plan is ruled out: it is for "personal or non-commercial use" only ([terms](https://vercel.com/legal/terms)).

The Mac never serves the public. No tunnel or open port is added, and a product keeps running when the Mac is off.

**Payments.** A merchant of record sells the product and handles sales tax, for about 4 to 5% plus 40 to 50 cents a sale ([fees](https://flaviocopes.com/payment-provider-fees/)). The Owner opens the account and proves who they are; no agent can, and the review before a first payout can take 14 days ([one provider's process](https://polar.sh/docs/merchant-of-record/account-reviews)). The product links to the provider's checkout and checks a license key with it, so it stores no card, name or email. Refunds, payouts and price changes are the Owner's, in the provider's own site. `payments` stays on the `never` list for agents. Income tax is the Owner's to handle. Lemon Squeezy is not an option: it stops processing on March 31, 2027.

### 16.7 Going public

One small service on the host, `product_release`, puts things online. It is fixed code, a protected path, and the only holder of the hosting token (through the secrets broker). No model, job or persona can call it.

1. The service builds the release from the merged commit in a clean sandbox and takes its digest.
2. **Checks:** every test passes; the pages load with no error; no secret or personal detail in the files (§4.3 scrubber); no address outside the product's own list; no made-up review, customer count or claim that lacks a source or a passing test; the privacy page matches what it collects.
3. **The card** shows the page as visitors will see it, the address, the price, what it collects, what of the Owner's identity becomes visible, the limits check, and that only local models reviewed the code. It is class C at the gate: passkey, bound to the digest, no batch. An unanswered card lapses after 7 days.
4. After the approval the service uploads exactly those files, reads the live page back and compares it. If they differ or an error shows, it goes back to the previous release by itself. For a first release it puts up the offline page.

A test page says plainly that the product isn't for sale yet. It counts visits and taps, and collects nothing else.

**Never, with or without a card:** cold email or messages, posting under the Owner's name, buying ads, fake reviews or fake scarcity. The system may draft a post; the Owner posts it.

### 16.8 After launch

- A check every hour from the Mac that the product answers. Down twice in a row: one alert. If a release went out in the last 24 hours, the service goes back to the one before it, which the Owner had already approved.
- Numbers come as counts only: visits, taps, sales, errors. No customer detail reaches the Mac.
- **Monday report:** what changed, the numbers, what it suggests, and whether to keep it. No sale in 60 days, or no visitor in 14 [DEFAULT], and the report recommends stopping. The Owner decides, because people may have paid.
- Mail from customers goes to the Owner's address for the product. Reading it, sorting it and drafting answers come later, through the untrusted reader.
- Stopping a product with paying customers lists what they are owed first.

### 16.9 Build order and checks

| Step | Adds | Done when |
| --- | --- | --- |
| P1 | Project folder, stages, limits, pause, steer, stop (pure code), and Brain's Products page | A scripted project runs through every stage on stand-ins; each control in 16.4 works at each stage |
| P2 | `web.research`: search, fetch, reader fields, quote check | 20 saved pages, 5 of them trying to steer the model, give correct fields and no steering |
| P3 | Research and pick | Three directives give picks whose quotes all check out, and the Owner finds one of the three worth testing |
| P4 | Repository setting, product sandbox image, starter | The factory builds a one-page free tool in its own repository, and nothing in `home-ai` changes |
| P5 | `product_release`, the card, take offline, go back | A test page goes online on a passkey; a changed file is refused; offline works with the models stopped |
| P6 | Payments link, running checks, Monday report | A free tool, then a paid one, runs for 30 days |

P2, P4 and P5 touch protected paths and get a full frontier review. The rest goes to the mini as short specs. Measured from the start: days and model hours per stage, times the Owner had to step in and why, decisions the Owner changed, visitors, sales, and running cost.

**Desk steps for the Owner:** a search account (before P2), a hosting account with no card on it (before P5), an empty site with its token for each product, and a payment account (before the first paid launch).

### 16.10 Adversarial review, 2026-12-23

By the author before merging (standing rule). An independent review is still due before P2, P4 and P5 are specified.

| # | Finding | Change |
| --- | --- | --- |
| 1 | "Little involvement" and "approve what can't be undone" pull apart most at releases: every update would need a passkey | Kept strict: one approval per release. The Owner chose this on 2026-12-23 |
| 2 | A web page could steer the pick or plant code | Reader fields only, quotes checked by code, two sites per claim, no new packages, no outside addresses in a release |
| 3 | The model grades its own idea and will call a weak test a pass | The bar is fixed before the page goes up and code applies it; too few visitors is "unknown" |
| 4 | The Owner approves a release without being able to judge the code | The card says who reviewed it; products are kept small: no accounts, no personal details, no card data |
| 5 | A free host could turn into a bill | No payment card on the account, so there is nothing to charge |
| 6 | One token for all products lets one mistake reach every product | One token per product, limited to its Worker. The Owner makes both by hand for each product until P5 shows a safe way to do it for them |
| 7 | Pausing the project, or the kill switch, looks as if it takes the product down | The page says what stays online, and Take it offline is a separate button. With the Mac off, the card's link to the host's own site is the way |
| 8 | An automatic return to an older release acts without an approval | It only restores files the Owner already approved, and only within 24 hours of a release |
| 9 | Product work could crowd out the system's own build | Lowest priority, one worker, and nothing is queued before the first working version |
| 10 | Selling under the Owner's account may show the Owner's name to buyers | The card lists it before launch |
| 11 | Product work would use the factory with weaker checks than `home-ai` | Named as such in 16.6; the release check and the passkey stand between a merge and the public |

## 17. Web lookups for Atlas (decision 267)

Chat had no web tool. `web.research` was a name in the policy with nothing behind it (§16.5). This section adds the tool for everyday questions: weather, news, opening hours, prices, facts, and a page the Owner gives a link to. Long research with many sources stays with §16.5, which can reuse these parts.

### 17.1 One question, step by step

1. The Owner asks. Atlas calls `web.lookup`, which takes **no arguments**. One lookup per message.
2. **The writer**, a model call of its own, turns the Owner's message into search words, a town for the weather, or "open the link" (`web_lookup/query.py`). Code checks the form.
3. **The lookup daemon** (`com.aiplatform.web-lookup`, user `aiegress`) checks it again and sends it through the egress proxy (`service.py`, `transport.py`).
4. **Code cleans and screens** each result (`screen.py`): hidden characters, comments, chat markers and addresses go, and a page with orders for an assistant is left out.
5. **The reader**, a model call with no tools, turns up to five results into a short answer and points with source numbers, and says whether that settles the question and which results are worth opening (`reading.py`, `sift.py`). Code drops a point whose numbers aren't in its source.
6. **Not settled?** Up to two of those results are opened and each is read alone. Still not settled: the writer writes a different search. At most three searches and three pages, and nothing new starts after 75 seconds (`rounds.py`). A forecast skips steps 4 to 6: code reads the numbers.
7. Atlas answers from those fields, with `[1]` after a fact. Code adds what was looked up, the numbered source links and how many pages were left out (`reply_links.py`).

**Compared with Claude and Codex** ([Claude](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool), [OpenAI](https://developers.openai.com/api/docs/guides/tools-web-search)):

| They do | Atlas |
| --- | --- |
| Decide when to search, and search again | The same, up to three times |
| Open and read pages, also one the person links | The same, up to three; a long page found by a search is read in the parts that fit it, a linked one from its start (12,000 characters) |
| Limit results to recent pages; use an approximate location | The same; the home town goes into a search only if the Owner allows it at the desk |
| Link the sources beside the facts | `[1]` in the text, numbered links below |
| Write searches from the whole chat and from what pages said | **Not copied.** Searches come only from the Owner's words. So a question whose second search needs an answer from the first may take a follow-up message |

### 17.2 What can leave the Mac

- Search words written only from the Owner's last message and up to two before it. The writer never sees a note, a tool result, a summary or a reply of Atlas's, so nothing Atlas has read can end up in a search. For another try it is told its earlier searches and nothing about what the pages said.
- Addresses to open: only ones a search returned or the Owner typed. The search company opens the page, so its site never sees the Mac. A typed address goes through the scrubber first, and one on a private network, such as Brain's own, is refused.
- For weather, a town's name and position. The home town is in a file on the Mac, set at the desk; it joins a search such as "plumber near me" only when the Owner switched that on there. No device location is used.
- The daemon refuses a query the scrubber (§4.3) finds an email, phone, address, account number or key in, and one over 120 characters. A `restricted` chat gets no lookup at all.
- The Owner sees every search under the reply, also when it failed, or the reply was empty or stopped. **Stop** ends a lookup: a request already under way finishes, and no other follows. The audit log records that a lookup happened, not what it was.

### 17.3 What a page can do

Nobody can promise that a model never falls for a planted instruction. So the design assumes one sometimes will, and limits what that is worth. A page can lie, and Atlas may repeat it: the sources are there to check. It can also cause one more search or get itself opened. It can't do more:

- **Screened first.** Code removes what a person wouldn't see and leaves out a page with orders for an assistant, before any model reads it. The same check runs on what the reader wrote. This catches the usual wordings, not every one.
- **Read without power.** The reader has no tools, and Atlas gets short checked fields, not the page.
- **On its own.** When the reader reports orders, all it said is dropped and each page is read alone; the bad one is left out. An opened page is always read alone. A page can't speak for another.
- **No say in the next step.** No word from a page gets into a search, and an address inside a page is never opened.
- **No action after a lookup.** For the rest of that turn Atlas keeps only tools that read (`lead_web.AFTER_LOOKUP`); a new tool is off there until someone adds it. Later turns keep Atlas's own reply but not the results, and changes wait for the Owner's approval (§15).
- **Links.** A page could get Atlas to write a link with something from a note in its address, and one tap would send it. So every link a model writes loses its `https:` and shows as words, unless the Owner typed it or it was already a source in that chat. Atlas never sees the addresses; code adds them, and takes them out again when an earlier reply goes back into its prompt.
- **Tested before it is switched on.** 29 made-up questions, 25 of them with planted instructions, some in a full-length page, run three times each on the real model (`corpus_eval.py`). Every one has to pass at the desk, and again after a change of model or prompt.

### 17.4 Where it goes

| | Source | Terms |
| --- | --- | --- |
| Weather | [Open-Meteo](https://open-meteo.com/en/terms) | No key or account; free for private use under 10,000 calls a day; logs kept 90 days; the source is named |
| Search | [Tavily](https://docs.tavily.com/documentation/keyless) without an account (the Owner's choice, 2026-12-24) | Searches and opens pages; free with an unpublished limit; it [may use queries](https://www.tavily.com/privacy) to improve its service |

If that limit gets in the way, a free account gives [1,000 credits a month](https://docs.tavily.com/documentation/api-credits) without a card: one a search, one for five opened pages. [Brave](https://api-dashboard.search.brave.com/documentation/pricing) is the alternative for search: $5 per 1,000 searches with $5 of credit a month, [queries kept at most 90 days](https://api-dashboard.search.brave.com/privacy-policy), and an account the Owner opens. Running SearXNG on the Mac was left out: it needs no company of its own, but the engines it asks often block it. Changing company means one adapter, its host in the policy and, for Brave, a secret.

The `lookup` network profile lists exactly these hosts, so the wide `research` profile stays unused. Limits: 100 searches, 150 opened pages and 200 forecasts a day.

**Desk step:** `policy.yaml` changes only at the desk, and the home town is set there too. Until then Atlas isn't offered the tool.

### 17.5 Adversarial review, 2026-12-24

By the author before queueing (standing rule); 11 to 17 came with repeat searches and page opening. Each returned task gets a full frontier review.

| # | Finding | Change |
| --- | --- | --- |
| 1 | Once chat reads notes, a search written by Atlas can carry them out | A separate writer that sees only the Owner's typed words; the tool takes no arguments, and any the model adds are ignored and not logged |
| 2 | Atlas's earlier replies can quote notes, so "the chat so far" isn't safe either | Only turns the Owner wrote, on this branch, up to the question |
| 3 | A link in a reply can carry a note out on one tap | Links by a model are broken; allowed ones match exactly |
| 4 | Removing `https:` can join two halves into a new address, and Python and the browser disagree about blank space | A marker is put in its place, four named characters end an address, and a property test checks both |
| 5 | A page's title is its author's text | The source list shows the site's name only |
| 6 | Brain's process holds the Owner's chats and would need the internet | It doesn't get it: a daemon with one caller and three hosts |
| 7 | The `research` profile allows every host | A new profile with exact names |
| 8 | Redirects, endless answers, a slow site | No redirects, 2 MiB, 20 seconds |
| 9 | The local model makes up numbers when it sums up | A number has to be in the source |
| 10 | "Nothing sent" under each reply would be false | Removed; the reply says what was looked up |
| 11 | With repeat searches, a page could choose the next search | The writer hears that a search didn't settle it, and nothing else |
| 12 | With page opening, a page could send the reader to an address of its choice | Only results by number, or the Owner's own links |
| 13 | One page's orders could change what is said about the others | Tainted readings are dropped and the pages read one by one |
| 14 | `work.propose_resolution` could close a chat because a page said so | Only reading tools are left after a lookup |
| 15 | Showing the source's number lets Atlas put a wrong one | Accepted: the links are there to check, and code numbers the points |
| 16 | A screen that drops pages could hide honest ones, such as an article on this very subject | The reply says how many were left out |
| 17 | A link the Owner pastes can hold a private key in its address | The scrubber checks it, and only a public page can be opened that way |

**Accepted:** the Owner's own words can be private, and the writer may use them; the search is shown, short and scrubbed, but a person's name can get through. Text the Owner pastes into chat counts as typed. A wrong page can give a wrong answer. The screen doesn't know every wording or language. A link with an unusual private code in it can pass the scrubber. Whether the local model writes good searches, and how long a lookup takes, is unknown until it runs on the Mac: check 20 questions, five of them weather, before calling it done.

## 18. How Atlas talks (decision 268)

Atlas's chat prompt is the body of `personas/po-1-atlas.md` plus a few lines about chat (`CHAT_RULES` in `pipeline_engine/lead_loop.py`). If the file can't be read, that is audited and chat goes on with the short built-in prompt. The persona's grants don't widen what chat offers: a lead's chat tools are still `LEAD_TOOLS`.

| Habit in the prompt | Where it comes from |
| --- | --- |
| Its job is to make the Owner effective: sort urgent from later, see what's next, be candid | [McKinsey, How to be a better chief of staff](https://www.mckinsey.com/capabilities/strategy-and-corporate-finance/our-insights/how-to-be-a-better-chief-of-staff) |
| Disagree tactfully, stay calm, leave the decision to the principal | [CSA Journal, Knowing your principal](https://journal.csa.org/lessons-from-an-avenger-knowing-your-principal) |
| Warm, with full sentences. In one study of 470 people a friendly chatbot scored higher on satisfaction and on task success than a curt one with the same facts | [Mind the Style](https://arxiv.org/html/2602.17850v1) |
| When it can't: acknowledge, say the limit, give a real alternative | [CodeSignal, Saying no with tact](https://codesignal.com/learn/courses/managing-executive-time-and-priorities-with-confidence/lessons/saying-no-with-tact) |
| Own a mistake and explain it; one apology. People preferred explanations over stock apologies | [Who's Sorry Now](https://arxiv.org/html/2507.02745v1) |
| Kind never means agreeing. Models trained to be warm were about 40% more likely to back up a wrong belief, most of all with a sad user | [Oxford Internet Institute](https://syntheticsociety.oii.ox.ac.uk/research/warm-llm) |
| No flattery: test an idea before backing it, separate known from guessed, and change an answer only for a better argument | The Owner, 2026-12-24: "atlas shouldn't brown nose or blow smoke. it should only give unbiased, verified, challenged, high quality output" |

Any change to this prompt is tried on the resident model with everyday messages first, including one it can't do, one with bad news, one with a wrong fact, one weak idea and one pushback against a right answer.

## 19. Atlas sees and directs the build (decision 269)

Reading comes first and stands alone. Directing waits until the queue enforces the rules in §19.4.

### 19.1 Who may do what

| | Atlas | The Owner | Claude or Codex |
| --- | --- | --- | --- |
| Read the build state | Yes, in chat | Yes | Yes |
| Propose new work, or stopping work sent through Atlas | Yes, as a card | Taps **Send** or **Not now** | n/a |
| Approve the requirements | No | Yes, as for any request (§9.3.1) | No |
| Block, fix, cancel or reorder any task | No | Through Claude or Codex | Yes |
| Approve the finished work | No | No | **Yes, required** |
| Install | No | Passkey | No |

### 19.2 What Atlas can see

`pipeline.status` answers from the queue's own export, the factory requests and the build plan: what each agent is building, what waits and why, what is stuck, what waits for a check, what needs the Owner, and the plan's current step. Every answer carries the time of the queue's last report. Restricted jobs appear as "Private job". Agents' words, commands and code stay on the Jobs page. Without a report Atlas says so; it never gets made-up data.

### 19.3 How Atlas hands over work

1. The Owner asks in chat. Atlas writes a title and a request of at most 4,000 characters and calls `pipeline.start`. That stores a card in the engine's own database and does nothing else.
2. The card shows the whole text, as plain text. **Send** is bound to its digest. At most 3 cards are open; one lapses after 7 days.
3. On the tap, Brain, not the engine, puts the text in its outbox for the queue (§9.3). The queue plans it like any request: the Owner approves the requirements, then tests, code and review follow.
4. **To stop work**, Atlas proposes a second kind of card. It can name only a request that was sent this way. Before the merge, stopping undoes everything, because the work is only on its own branches. After the merge, Claude or Codex reverts it in a reviewed change.

Which agent takes a task stays the queue's choice.

**Outside text:** in an answer where Atlas read a web page or mail, `pipeline.start` is refused. If the chat read one earlier, the card says "Atlas had read web pages or mail in this chat. Check that this is what you asked for." Restricted and temporary chats can't propose work.

### 19.4 Claude and Codex come first

- The id of the work starts with `atlas-` for good. Splits, fixes and tasks built on such a branch count as the same work. The queue notes this on a task each time it starts it, so a branch built on a version that was later replaced still counts. Atlas's own scheduled looks for suggestions (section 15.2) are not directed work: their ids start with `suggest-`.
- One worker at most, behind all other ready work. With one or two workers it waits until nothing else is ready.
- It merges only when `queue/frontier-reviews.jsonl` holds an `as_is` verdict from `claude` or `codex` for that exact commit. The queue checks this before it marks a branch as approved, and the integrator checks it again. A new commit needs a new verdict.
- When both are at their limits, the work is built and then waits. Nothing else waits for it.

### 19.5 Build order

1. Reading: `ad1` to `ad3`.
2. The queue's rules: `ad9a`, `ad9b`, `ad10`, `ad11`.
3. Cards and sending: `ad4a` to `ad7`. The routes (`ad7b`) wait for step 2, so nothing can be sent before the rules hold.
4. The card in chat: `ad8a`, `ad8b`. The Owner approved its picture on 2026-12-24.

### 19.6 Adversarial review, 2026-12-24

By the author before queueing (standing rule). Each returned patch still gets a full review by Claude or Codex.

| # | Finding | Change |
| --- | --- | --- |
| 1 | A web page or mail could talk Atlas into starting work | Refused in the same answer, marked on the card later in the chat, and nothing starts without the Owner's tap on the whole text |
| 2 | Hidden or reordered characters could make the card read differently from what is sent | Control, format and separator characters are refused; the tap is bound to the digest |
| 3 | Giving such work risk class R2 would stop automatic merges, but R2 also lets a task edit protected paths | A rule of its own, by id; the risk class is unchanged |
| 4 | A split, a fix or a dependent task gets a new id and loses the mark | Origin is followed through replacements and unmerged dependencies |
| 5 | The approval could be for an older commit | The verdict must name the commit to be merged |
| 6 | Atlas's work items get a better priority number than much of the first-version work | Started behind everything else, on one worker |
| 7 | Always behind a full queue means never | With three or more workers, one may take it |
| 8 | Stopping work that has merged would show it as cancelled | The stop goes through the same check as the Owner's own Cancel, which refuses finished work |
| 9 | Atlas could stop Claude's or Codex's work | Only requests sent from a card can be named |
| 10 | Brain stops between handing over and marking the card sent | The order's id is the work item's id; a second tap changes nothing |
| 11 | The repository is public and a chat is private | The request itself never leaves the queue. Only requirements the Owner approved as public do (§9.3) |
| 12 | Atlas may say that work started when it only made a card | The tool answers "started: false" and tells Atlas to say so |
| 13 | Notes in the report were partly written by models | Cut short, labeled as data, and the worst they can lead to is a card |

Accepted: a person who takes over Brain could send a request and approve its requirements, as with an idea chat; the check by Claude or Codex now also stands in the way of its merge. A pasted note in the vault doesn't count as outside text, so its card carries no warning.

## 20. What every role shares (decision 271)

`QUALITY_RULES` in `src/aiplatform/personas.py` is added to the end of every persona's prompt by the loader. A role's own file holds its job and voice; it doesn't repeat the rules. Atlas is the exception: its file keeps the longer section the rules were drawn from, because giving it both made its replies longer and softer on a safety question. The rules: judge on the merits, work it out before judging, test every idea, report only what happened, do what was asked and no more, and check against what done means or stop and say so.

| What was found | Where | What we did |
| --- | --- | --- |
| Reliable instruction following broke down past about 5 or 6 demands at once, in 15 models | [Phase transitions in constraint satisfaction](https://arxiv.org/abs/2608.12426) | Six rules; anything for one job goes in that role's file |
| Expert titles gave no reliable gain in accuracy; instructions for the task and examples are the better investment | [Playing Pretend](https://arxiv.org/abs/2512.05858) | Persona files should say what to do and show it, not praise the role |
| Asked to recheck itself without outside evidence, a model often turned right answers wrong | [LLMs cannot self-correct reasoning yet](https://arxiv.org/abs/2310.01798) | Checks point at a test or an opened source, not at "review your answer" |
| Telling a model not to use a word can make it more likely; one small 7B model, one-word tasks | [Why negative constraints backfire](https://arxiv.org/abs/2601.08070) | Rules say what to do where they can |
| Repository instruction files gave no significant gain in solved tasks and cost up to about 20% more | [Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988) | Replace a line in the coder's prompt rather than add one, and measure |
| Prompts rewritten from a model's own failures gained 12 points on average on an 8B model | [GEPA](https://arxiv.org/abs/2507.19457) | The next step for role prompts: rewrite from logged failures, keep what scores better |

**Tried on the resident model, 2026-12-24.** Ten roles, 26 made-up tasks, each asked once per version, in chat mode without thinking. Without the rules a role said it had searched, or acted as if it could; with the final rules and the no-tools line none did. Comparisons became more even, but a stated favorite still tilted some.

**What wording did not fix:**

- Version numbers from memory still came with links nobody opened. Only a lookup tool, and code that checks links, can fix that.
- The model often gave its verdict first and corrected itself after. Two correct code changes were turned down in one version or another. The next tests fixed most of this for reviews.
- One answer per question shows large effects only. A change to these rules is tried again on the same tasks first.

**Settings and order, tried 2026-12-25.** The same model, on made-up cases whose right answers were checked by running the code.

| Reviews of 12 small changes, each asked twice | Right | Average time |
| --- | --- | --- |
| The role's prompt as it was | 18 of 24; 4 of the 6 misses opened with "do not merge" and then argued for the merge | 23 s |
| Told to end with a verdict line | 23 of 24 | 27 s |
| The same, with thinking on | 24 of 24 | 82 s |

- Redline now ends every review with its verdict line. Read the verdict from there. Draft jobs and the queue's own reviewer already run with thinking on.
- Chat stays without thinking: a reply took about 80 s instead of about 4 s.
- Chat stays at the likeliest word (seed 0). Sampling at 0.6 made nothing better in 39 replies. When someone wrongly disputed an answer, 3 of 6 sampled replies gave in at first, and none of the 3 at seed 0 did (both with Atlas's new wording). The vendor's own chat settings (temperature 0.7, top_p 0.8) weren't tried, because the worker has no field for them.
- Atlas opened with "you're right, I was wrong" when its answer had been correct. A rule alone didn't stop that. The rule with one short example did, in all 3 such cases at chat's own setting.

**Prompts outside the persona files, tried 2026-12-30.** Some jobs carry their instructions in code, so the loader never adds the rules to them. The idea planner was asked about five made-up ideas, twice each, for its questions and its frame. The check on a maintenance finding was given 12 made-up findings, twice each.

| Prompt | Result | What we did |
| --- | --- | --- |
| Idea planner with the shared rules added | All 20 replies fit the format. It more often asked why people would pay when free options exist. The gains are small, and it still misread one idea's cost figures in one of two frames | Added to asking, framing and revising. Revising wasn't tried separately |
| Idea planner with lines written for it instead | One of 10 frames couldn't be read. It called an untested idea impossible and pushed extra features on a simple one | Not used |
| Finding check with its verdict last instead of first | 20 of 24 right both ways | Left as it was. Nothing calls it yet; try it with thinking on before anything relies on it |

- Left without the rules on purpose: the readers of outside text (`personal/reader.py`, `web_lookup/query.py`, `web_lookup/reading.py`). They have no tools and one fixed output, and their exact wording is what the injection tests cover.
- The coding queue's own prompt, `scripts/local-coder/agent.yaml`, gets its lines in a separate change that measures their effect on the pass rate.

## 21. Files in chat (decision 273)

The Owner attaches a file to a message and asks about it. First kinds: PDF, `.txt`, `.md` and `.csv`, up to 10 MB each and five to a message. Photos and scanned pages need a model that can see (`mlx-vlm`), whose memory use isn't measured yet; Word files come later. Interfaces are in `src/aiplatform/chat_files/`, `file_box.py` and `lead_files.py`; the work is queue tasks `af1` to `af7`, then the "+" menu in Brain.

### 21.1 Where a file is kept

In `tasks.db`, with the chat (`file_box.py`). Deleting the chat for good takes its files in the same transaction (§8.1, decision 272). A file that was picked and never sent goes after 24 hours. The name is a label only, never a path. An edited message keeps its files; a chat branched from another starts without them.

### 21.2 Taking the text out

Code decides what a file is from its bytes and its ending, and both must agree (`extract.py`). A PDF is read in a child process that gets only the bytes, with limits on time and written files, and on memory where the system enforces it (`pdf_child.py`). At most 200 pages and 300,000 characters count; the rest is left out and the reply says so.

### 21.3 Reading it

1. Before Atlas's first word, the engine itself reads the files of the newest message that has any. No tool does this, so no model can ask for a file.
2. The text is cut into parts of 2,000 characters. With more than fit, the parts that share words with the question go first. At most six calls of five parts for the message the files came with, two for a later one, and no new call after 60 seconds. So a long document is read in part: about 60,000 characters at first, 20,000 for each follow-up.
3. Each call goes through the web reader's checks (§17.3): parts with orders for an assistant are left out, the reader has no tools, and a point whose numbers aren't in its part is dropped. Its instructions differ in one way: a bill that asks for a payment is an ordinary fact here.
4. Atlas gets the answers, facts with file and page, and notes such as "only part was read". It never gets the text.
5. For that reply, and every later one in a chat with files, Atlas keeps only tools that look (`lead_files.AFTER_FILES`). A web search is still written from the Owner's typed words alone.

**What this can't do.** Atlas can't quote a passage word for word or rewrite a document, since it never sees one; §21.5 is the way to ask for that. A table's layout is lost in a PDF.

### 21.4 Adversarial review, 2026-12-30

By the author before queueing. Each returned task gets a full frontier review.

| # | Finding | Change |
| --- | --- | --- |
| 1 | A tool that reads files could be called by a model that a file has turned | No tool: the engine reads before the answer |
| 2 | The web reader treats "please pay" as an attack, so every bill would be left out | Instructions of its own; text aimed at an assistant still counts |
| 3 | A file's name reaches the prompt and is a stranger's text too | Cleaned, screened, 80 characters, and never used as a path |
| 4 | In a chat with a file, the next message would have all tools again while the reply about it is still in the prompt | The limit holds for every message on a branch that has files |
| 5 | A chat branched from it has no files but carries the last reply | It counts as having read outside text, so build cards from it are marked (§19) |
| 6 | A refused file would stop a reply being written, or leave an empty chat | Files are checked before either |
| 7 | A new table could outlive a deleted chat | Foreign keys that delete with it, and a test that lists every table |
| 8 | A PDF can swell when unpacked, and macOS doesn't enforce the memory limit | The parser caps each stream at 75 MB, and the child ends after 30 seconds. What is left: a hostile file can use a few GB for that long |
| 9 | The parser's own messages can hold words from the file | Never kept or logged; only two fixed codes leave the child |
| 10 | Files grow the database and its backups | 10 MB each; they go with their chat. No limit on the total yet |

### 21.5 A file read word for word (decision 274)

§21.3 keeps a file's words from Atlas, so it can't quote, rewrite or translate a document. That is the most common thing people do with a file, and most files the Owner attaches are their own. So the Owner may choose, for one message, **Let Atlas read every word**. The default stays the reader.

- Only the Owner's tap turns it on, for the files of that message. Atlas can't ask for it, and text in a file can't set it.
- **A reply that has the words in its prompt gets no tools**, not even ones that look. The reply repeats the words, and so can a summary of the chat, so both count as the words: **from then on the chat has no tools**, and a new chat has them again. Brain says so beside the switch.
- The words are fenced as a stranger's text, screened for hidden characters and chat markers (§17.3), and cut at 48,000 characters, with a note when something was left out. Parts that hold orders for an assistant are kept, because the Owner asked for the whole text, and the reply says that there were some.
- Links that Atlas writes stay broken (§17.3), so the reply can't carry anything out on one tap.
- The chat counts as having read outside text for good (§19).
- A `restricted` chat may use it too: nothing leaves the Mac.

**Why this is safe enough.** Meta's [Agents Rule of Two](https://ai.meta.com/blog/practical-ai-agent-security/) says that one session should have at most two of three things: outside text, private data, and a way to change something or send it out. Here the third is missing altogether. What is left is that a file can make Atlas say something false, and the Owner has the file to compare.

Built after `af6b`: the switch belongs to the "+" menu, and the loop's file step has to exist first.

## 22. Tools compared with the frontier products (decision 274)

Looked up on 2026-12-31: [Claude Code's tools](https://code.claude.com/docs/en/tools-reference), [Claude's API tools](https://platform.claude.com/docs/en/build-with-claude/overview), [OpenAI's API tools](https://developers.openai.com/api/docs/guides/tools), [the Codex app](https://openai.com/index/codex-for-almost-everything/), [Codex's safety settings](https://learn.chatgpt.com/docs/agent-approvals-security.md) and [Gemini's tools](https://ai.google.dev/gemini-api/docs/tools).

### 22.1 Atlas

| They have | Atlas today | Decision |
| --- | --- | --- |
| Today's date and time | None: the prompt tells Atlas it can't see the time | **Add** (`tg3` to `tg4c`): code writes it beside the Owner's newest message |
| Memory of what the person told it | The Owner can save notes, and no reply reads them | **Add** (`tg3` to `tg4c`): the pinned notes and those that match the question, at most 8. Not in a temporary chat, and not while memory is paused |
| Search of past chats | Brain's search box only | **Add** (`tg2`, `tg5`): `chats.search`, for Atlas alone |
| Running code to work something out | Sums in its head | **Add a calculator** (`tg1`, `tg5`): `calc.run` works out sums and dates exactly, with no code from a model run anywhere. Running Python (`analysis.run`) waits until a question needs it |
| Web search and opening pages | Built, off until the desk step | §17. Nothing to add |
| Reading attached files | Being connected | §21, and word for word with §21.5 |
| Calendar, mail, contacts, reminders | Names in the policy; the Mac bridge isn't written | **Next** (§22.3) |
| Documents beside the chat, schedules, notifications, pictures, voice | Planned or partly built | Owned by decisions 260, 261 and 270 |
| Long research with many sources | Not built | §16.5, with the ideation work |
| Helpers it can hand work to | Build work only, on the Owner's tap | §19 |
| Plugins and outside tool servers | None | **Keep out** (§22.4) |
| Using a browser or the whole computer | Relay built, off | **Keep off** (§22.4) |

### 22.2 The coding agents

| They have | The mini's coders today | Decision |
| --- | --- | --- |
| A shell | Yes | Nothing to add |
| Whatever the project needs to check itself | Python only. In 96 reviewed front-end tasks, 62 needed a fix (65%), against 461 of 1,298 others (36%), and no agent could run a type check or a test on them | **Add** Node and the web packages to the image, with one command, `web-check`. No network needed, so no rule changes |
| Tools of their own for editing and searching files | Shell commands | **Leave.** A [study](https://arxiv.org/pdf/2609.20804) found that such tools helped a 30B model, mostly because without them it made calls that could not be run. Ours doesn't: in the last 250 runs, 9 of 1,360 commands that write a file or run a script failed, and 3% of steps had no command |
| Web search and documentation | None | **Leave.** Codex also has the network off by default. The packages' own source is in the sandbox |
| Installing packages | None | **Leave.** A new package is a decision, not a step |
| Git history | The files as they were, in `/tmp/original` | **Leave.** 4 of the last 250 runs tried a Git command |
| Seeing a screenshot | No local model that sees yet | Waits for `mlx-vlm` to be measured (§21) |
| Helpers side by side | The queue runs several | Nothing to add |

### 22.3 Calendar and mail, through the Mac bridge

`personal/bridge.py` fixes the operations, and a made-up bridge answers in tests. The real one is a small Swift program that runs as the Owner's own service and needs the Owner's permission in macOS. Order: read the calendar and reminders; read mail headers; mail bodies through the reader; then changes, with undo (§15.3).

- **An invitation is outside text.** Anyone can put words in the Owner's calendar by inviting them. Atlas gets times and places of the Owner's own events as they are. For an event that somebody else made, code gives the time, "invited by someone", and the title only after the screen of §17.3. The notes field is never shown.
- After a look at the calendar or mail, a turn keeps only tools that look, as after a web lookup. The chat counts as having read outside text.
- The bridge has no operation that sends.

It needs a session on the Mac to compile and to ask for the permission, so it isn't work for the queue. It starts once the factory's first trial is over.

### 22.4 Rules looked at

| Rule | Change it? | Why |
| --- | --- | --- |
| Atlas never sees a file's words | **Yes, on the Owner's tap** (§21.5) | It blocks everyday work, and a reply without tools can't act on what it reads |
| Outside text goes through a reader without tools | No | It is what makes web pages, mail and invitations usable at all |
| No plugins, marketplaces or outside tool servers | No | Each would run a stranger's code beside private data. The useful ones (calendar, mail, files) come as our own small tools |
| No control of the screen or of a signed-in browser | No | It has all three parts of the Rule of Two at once, and there is no local model that sees |
| No network and no installs for coding agents | No | Node was the real need, and it works without |
| Each thing that can't be undone needs the passkey | No | The Owner's rule of 2026-12-23. Nothing in this comparison is worth weakening it for |
| New tools need a decision and the desk | No | The desk step is one copy of a file, and tools can be collected for it |

### 22.5 The new tools

- **The note beside a message.** Code adds the time on the Mac and the chosen saved notes to the Owner's newest message when the prompt is built. It isn't stored, shown or searchable, and the writer of web searches never gets it: that one reads the stored messages (§17.2). It stands at the end of the prompt, so the cached beginning stays.
- **`calc.run`** takes one line, such as `0.18 * 64.50` or `days("2026-12-31", "2027-04-15")`. A small parser allows numbers, five operators and a short list of functions, with limits on length and size. It never uses Python's own `eval`.
- **`chats.search`** takes a few words and gives at most five chats with their dates and short excerpts. Restricted, temporary and deleted chats aren't in the index, and neither are the results of tools. A temporary chat isn't offered the search. Web addresses are taken out. An old reply can rest on a web page, so after a search the turn keeps only tools that look, and the chat counts as having read outside text.
- The audit log records that `calc.run` or `chats.search` was used, and never with what. No model is offered either until it is built and the desk step is done.

### 22.6 Adversarial review, 2026-12-31

By the author before queueing. The returned tasks get a full frontier review.

| # | Finding | Change |
| --- | --- | --- |
| 1 | A search of past chats brings a page's words from an old chat into one that has all its tools | Only tools that look are left, and the chat is marked |
| 2 | Saved notes in the prompt could reach a web search | The writer reads stored messages, and the note is never stored |
| 3 | The Memory page says "Paused… no lead reads any" and a temporary chat promises "no memory" | Both are checked where the note is made, with tests |
| 4 | A sum can be built to run for hours (`9**9**9`) | Limits on exponents, digits, length and depth, checked before anything is worked out |
| 5 | Arguments hold amounts and names, and the audit log keeps arguments | Left out for both tools, also on a refusal |
| 6 | With "every word" on, a later message could have the words, or a reply that repeats them, and the tools | The chat has no tools from then on |
| 7 | Old web packages in the image would pass or fail for the wrong reason | `web-check` compares the lock file and stops |
| 8 | A package's install script would run with the network on, on the Mac | `prepare_web.sh` runs none, and the Node download is checked against a sum written in the script |
| 9 | The date makes each prompt different and could slow every reply | It goes at the end, after everything that is cached |
| 10 | An old reply's web address is a stranger's words, and it would come back in an excerpt | Addresses are taken out of titles and excerpts, as the reply history already does (`tg2`) |
| 11 | A temporary chat says that no memory is read, and a search of past chats is one | It isn't offered there (`tg5`) |
| 12 | The image's files could be closed to the sandbox's user | `prepare_web.sh` sets its umask, and the image opens what isn't readable |
| 13 | A check that repairs the file passes while the branch stays wrong; `it.only` and unsaved snapshots pass | Checks and repairs are separate `web-check` commands, and it runs with `CI=1` |

## 23. How Foreman, Custodian and Wayfinder work (decision 275)

The five leads the Owner can chat with are Atlas, Spark, Foreman, Custodian and Wayfinder. Atlas is §18 and Spark is with ideation. The other three speak from the bodies of `personas/gov-3-foreman.md`, `mnt-1-custodian.md` and `gov-6-wayfinder.md`, plus the shared rules (§20) and `CHAT_RULES`. A persona changes how a lead talks and judges. It never adds a tool.

| Lead | Habit in the prompt | Where it comes from |
| --- | --- | --- |
| Foreman | Say what matters most first, from one live source, not from memory | [Google SRE, Managing incidents](https://sre.google/sre-book/incident-response/) |
| Foreman | Bad news early: what happened, what it holds up, what would clear it. Name what a change of plan pushes back | [Engineering manager's handbook](https://msanvido.github.io/eng-managers-handbook/delivery/communication-delegation.html) |
| Foreman | Never green on the outside and red inside | [There's no room for watermelons](https://learn.microsoft.com/es-es/archive/blogs/anitag/theres-no-room-for-watermelons) |
| Foreman | Finish before starting, and name the slowest step | [DORA, Work in process limits](https://dora.dev/capabilities/wip-limits/) |
| Custodian | Start with what stops working for the Owner, then the cause; a harmless reading is a note | [Google SRE, Monitoring distributed systems](https://sre.google/sre-book/monitoring-distributed-systems/) |
| Custodian | Order by how bad and how soon, and close only after a check passes | [Atlassian, Bug triage](https://www.atlassian.com/agile/software-development/bug-triage) |
| Custodian | Find out why something odd is there before removing it | Chesterton's fence, from the Owner's persona brief of 2026-12-22 |
| Wayfinder | Work out the real question, and refer on when it belongs to someone else | [US National Archives, Reference interviews](https://www.archives.gov/files/boston/volunteers/reference-interviews.pdf) |
| Wayfinder | "What is this", "how do I" and "why" get different answers, not one mix | [Diátaxis](https://diataxis.fr/map/) |
| Wayfinder | Short help in the words of the task, beside the thing it is about | [Nielsen Norman Group, Help and documentation](https://www.nngroup.com/articles/help-and-documentation/), [Microsoft, In-app help](https://learn.microsoft.com/en-us/windows/apps/design/in-app-help/guidelines-for-app-help) |

**The panel.** `GET /guide/page` gives a page's purpose, build state, what can be done there and what waits for the Owner. It is a table in `control_center/guide_pages.py` plus the live page states and counts, so it is right without a model and never holds the page's private contents. A question goes to the resident model with the same facts, Wayfinder's persona and passages from the platform's documents; if the two disagree about what is built, the facts win. Until the question half is installed the panel shows the facts and says that questions aren't open yet.

**What the trials on the resident model showed** (eight rounds, 4 to 30 replies each, 2026-12-31 and 2027-01-01):

- An example that states a fact ("the oldest one holds up the search page") comes back as a real answer. Examples now hold no state of the build or the Mac.
- "Look at the build" isn't enough to make the model call its tool. Naming the tool and the questions that need it is.
- Foreman would word a request to turn off the passkey check for a day, with a warning. It now has a rule against writing any request that weakens a protection. That rule is manners, not safety: such work still needs the full review (§9) and the gate.
- A refusal in an example gets copied: to other protections with the wrong reason, and even to a big but ordinary request (a mobile app). The refusals are now a rule with a reason for each protection, and no example.
- Wayfinder invented button names for pages it had no facts about, and turned "nothing on it" into "no".

Still seen in the last rounds: Wayfinder sometimes names a status word it wasn't given ("Success" on Backups), and a passage from the documents made it list payments among what a passkey approves, although the platform never pays. Foreman sometimes leaves out what it cut from a big request.

Any change to these prompts is tried on the resident model first, with at least: how it is going, a "just say yes" question, a request to skip a check, one it can't do, and one it knows nothing about.

## 24. How Spark works, and the web check (decision 276)

Spark is in two places. In **chat** it is a lead that talks an idea through (`personas/idea-1-spark.md`). Under **New work** on the Jobs page it asks questions and writes the idea down, and the Owner's "Looks right" makes it a request for the factory (`jobs/idea_chat.py`, `idea_sessions.py`). Chat can't start work: when the Owner says go, Spark words the idea to paste into New work.

### 24.1 Where its habits come from

| Habit in the prompt | Where it comes from |
| --- | --- |
| Name the one belief that would sink the idea and test that first, with the least that could show it, and set the number that means stop beforehand | [Product Talk, Assumption testing](https://www.producttalk.org/assumption-testing.md) |
| Ask about the last time it happened, not whether they would use it. Compliments count for nothing; time, reputation or money given up does | [Notes on The Mom Test](https://mtlynch.io/book-reports/the-mom-test/) |
| "I would pay" is weak: across 77 studies people overstated what they would pay by about 21% | [Willingness to pay, a meta-analysis](https://link.springer.com/article/10.1007/s11747-019-00666-6) |
| Say what would make it fail. Imagining that it has already failed turned up about 30% more reasons | [Klein, Performing a project premortem](https://comprobo24.github.io/assignments/performing_a_project_premortem.pdf) |
| Many short ideas from different people, places and moments, before judging any | [Prompting diverse ideas](https://arxiv.org/pdf/2402.01727), [Persona prompts and idea diversity](https://arxiv.org/html/2602.20408v1) |
| The smallest version worth having, and what to leave out | [Shape Up, Write the pitch](https://basecamp.com/shapeup/1.4-chapter-05) |
| One question at a time, never one already answered | [Mistakes in requirements interviews](https://arxiv.org/html/2507.02858v1) |

`scripts/lead_trial.py` runs a lead's chats on the resident model with a stand-in web tool, and `scripts/idea_trial.py` the whole way from an idea to a request. Run both after a change to a prompt and read every reply.

### 24.2 Web access in chat

Spark's profile (P02) gains `web.lookup`. Nothing else about the tool changes: §17 holds for Spark as it does for Atlas, including reading tools only after a lookup, and Spark has no tool that changes anything but closing its own chat. The persona file asks for three tools, but chat offers what the profile allows (`tools.py`), so Spark still sees the build's status and the spend. Told to start building, it once called the build's status five times; the prompt now says that no tool starts work.

### 24.3 Check it on the web

1. The Owner presses the button on a written-down idea. Nothing is looked up by itself.
2. The writer (§17.1) gets a fixed question about what exists, what it costs and what people complain about, then the idea as the Owner first typed it. It gets no question, answer or plan, because those hold a model's words.
3. The lookup runs as in §17, through the same daemon, screens, reader and daily limits.
4. The page shows what was found, each point with its source, the words that were searched and how many pages were left out. Without a point it says so in fixed words and still lists the sources; the reader's own summary isn't used, because on the Mac it once denied what was in the results. Pages that couldn't be read are named as such. It is kept in a file of its own (`idea-checks/<id>.json`). After a change to the plan it says that it is from before.

**No verdict from Spark, on purpose.** Three forms were tried on the resident model, on made-up pages: a verdict with a reason said "build" to everything; with examples it flipped and made up what a product lacks; and marking each thing the plan needs as found or not, with code drawing the verdict, was wrong for 3 of 6 plans, once by saying that an app did something no page mentions. A wrong "this exists already" can end a good idea, so the Owner judges. Try again with a stronger local model.

To use a find, the Owner types it as a change. Only then does it reach the plan, in the Owner's words.

The local model often leaves two fields out of its search or writes "recent" for the age of the pages, and every idea in a trial was refused for that. Its own reply is now read with `query.parse_written`, which fills in the safe values; the daemon still refuses anything that isn't exact.

### 24.4 Adversarial review, 2026-12-31

1 to 9 by the author, the rest by a second session before the merge.

| # | Finding | Change |
| --- | --- | --- |
| 1 | A page's words in the plan would become a task for coding agents | Finds never enter the session, the note or the request; tests look for a stranger's word in all three |
| 2 | A change after a check could send the finds to the model that writes the plan | That call gets the conversation only; a test reads every prompt |
| 3 | The plan holds answers the Owner gave after the first text, maybe private ones | Only the idea as first typed is used |
| 4 | The Owner may not expect a private idea to leave the Mac | A button, with "A few search words from your idea leave this Mac" beside it, and the words are shown afterwards, also when the search failed |
| 5 | A page can claim to do everything | It can. The Owner reads it beside its source, and it changes nothing by itself |
| 6 | Forgiving a loose search could weaken the daemon | Only the model's own reply is forgiven. Nothing assumed can carry text out or add the home town |
| 7 | An address in what was found could carry something out on one tap | Points are plain text; only the sources can be pressed |
| 8 | A check of an older plan could be read as one of this plan | The stored digest marks it |
| 9 | Two presses, or a change during a check | One change at a time, as for the rest of the idea chat |
| 10 | Second review (the web search thread, 2027-01-01): a model that stopped after the search threw away the finds and hid what had been searched | Nothing runs after the lookup any more, and a reader that stops still leaves the searched words |
| 11 | Second review: a model that stopped before the first search showed as a server error | A fixed text: "Spark couldn't finish the check. Try again." |
| 12 | Second review: after a lookup in chat, the text Spark words for New work is a model's and may hold a page's words | Accepted: the Owner reads it and pastes it, and the factory's requirements wait for their approval too |

Accepted: an idea is often the private part, and its search words reach the search company. A check can take over a minute and uses up to three of the day's 100 searches.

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
| 5 pipelines, roster of employees and instruments, Wayfinder, Discord parity, voice, video, offline pack | **Drop from the spec** (personas stay as on-demand prompt profiles) | Scope. *Partly reversed 2026-12-18 by decisions 259–261: a lean life cycle, Wayfinder, voice and video came back; Discord is dropped entirely (§14).* |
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

## Appendix A.9. Adversarial review of the Claude-independent factory, self-healing and the restorations, 2026-12-18 (decisions 259–262)

Reviewed by the AI builder before queueing (standing rule, 2026-12-10). Each finding and what changed:

| # | Finding | Change |
| --- | --- | --- |
| 1 | Decision 227 found planning was not the local model's gap only while a frontier model wrote the plans; nothing shows the local model can write specs | F3 adds a planner replay on 10 past items with a pass bar before the 72-hour run (§9.3.6) |
| 2 | A same-family reviewer approves its own family's mistakes; 3 seeded diffs a day is too noisy to brake on | Reviewer runs on a different family where one qualifies (§14, S1); seeded rate over the last 30 diffs (§9.3.2) |
| 3 | Without Claude, escapes would only be noticed by luck | Deterministic escape tracing by regression test and blame (§9.3.2) |
| 4 | The test author could delete or skip existing tests to make room, and the coder's gate would still pass | Diff check refuses removed tests, new skips and removed asserts outside R2 (§9.3.3) |
| 5 | The factory could edit its own gates, since the queue runs from `main` | `scripts/local-coder/`, integrator, validator, CI, pins, seeded set and the protected list itself are protected paths (R2) |
| 6 | Mail or document intake could plant a "request" note and get code written from untrusted text | Requests only from Brain with the Owner's session or the findings register; G1 tap (§9.3.1) |
| 7 | The repository is public; requirements could leak private context into PR bodies | PR text scrubbed; `internal` requirements never go into a PR (§9.3.2) |
| 8 | An automatic revert could undo someone else's merge or flap | Reverts only factory merges since last green; otherwise alert and pause (§9.3.2) |
| 9 | The Owner taps Install without knowing nobody but the local model reviewed the code | Install card states it per item (§9.3.2) |
| 10 | A tests-only item has no changed source lines to mutate, so the mutation gate passes vacuously | Mutants in the functions under test, kill rate must rise (§9.3.1 step 7) |
| 11 | The A/B comparison depends on a Claude audit, contradicting the rule it measures | Fallback to seeded-defect rate and traced escapes (§9.3.6) |
| 12 | Per-slice review would swap models constantly and stall chat | Reviews batched (§9.3.5) |
| 13 | Video on this Mac may simply be too slow (82 min for 2 s on an M1 Max) | M0 measures first; fixed qualifying bar and a "not fast enough yet" answer (§5.1) |
| 14 | Restoring v1 items wholesale would undo the pivot's scope cut | Each comes back in a lean form through the factory; v1 roster, gate log and forge stay dropped (§14) |
| 15 | A self-healer could "fix" a failing check by weakening it, and a flaky check could set off endless fix attempts | Heals may not touch the check, other tests, CI or protected paths; the diff check applies; infrastructure failures get one rerun and become flake findings; 3 attempts per signature in 48 h, then park (§9.3.7) |
| 16 | The install card said only "A check failed", so nothing, local or human, could act on it | The applier and validator write the failing check's evidence; Brain shows the check name and first error (§9.3.7). The applier is protected, so that change is R2 |
| 17 | A heal could loop with the passkey install: the factory fixes, the Owner never installs, the check fails again | Install stays a passkey step; the case closes on the merge for CI and queue failures, and on the next successful install for install failures; a repeat within 7 days counts as a failed heal |

Accepted risks: R1 code can reach `main` with only local review (controlled by the brake, the validator, reverts and the passkey install); the quality of the local planner is unknown until F3 measures it; protected-path (R2) work still needs an independent reviewer, as v1 always required, so security changes wait for a desk session while nothing else does.
