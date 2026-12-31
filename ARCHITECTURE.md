---
id: DESIGN-0001
title: "Brain architecture"
type: design
status: approved
owner_role: ARC-1
approver: owner
created: 2026-10-28
last_reviewed: 2026-10-29
review_cadence_days: 180
risk_class: R1
work_item: null      # built before the work-item system exists
supersedes: []
covers: [src/control_center/**, src/aiplatform/**, launchd/**, config/**]
data_class: internal
---

# Architecture

> Written for the v1 plan. The module sections below still describe what is built, but the scope
> changed with the lean pivot (decision 251): see [docs/spec/build-spec-v2.md](docs/spec/build-spec-v2.md)
> for what is being built and [docs/STATUS.md](docs/STATUS.md) for where it stands. "Mock backends"
> below are for development only; the installed Brain shows no mock data.

Brain is a FastAPI server and a React app. The server owns no rules of its own: it translates
HTTP into calls on four backend interfaces and streams their events to the browser. The rules
(who may do what, what needs a passkey, what can never happen) live behind those interfaces, in
the approval gate, so Brain and Discord behave identically (spec 7.1, principle 3).

```
Browser (React)                    Brain server (FastAPI, 127.0.0.1:8406)        Backends
───────────────                    ──────────────────────────────────────        ────────
pages ── queries.ts ─ GET /api/v1/* ▶ routes/*  ──▶ ApprovalGate     ──▶ mock today,
      ── actions.ts ── POST/PUT ───▶  (no rules)  PipelineEngine        real services
      ◀─ events.ts ◀── SSE /api/v1/events ◀────── StatusAggregator      later (24.1)
                                                  LeadChat
                                                  EventBus (fan-out, replay)
```

## Server: `src/control_center/`

| Path | What it is |
| --- | --- |
| `__main__.py` | `python -m control_center`: loads the config and runs uvicorn on 127.0.0.1:8406 |
| `app.py` | Builds the app: security middleware, routers, error mapping, `/health`, static files |
| `config.py` | Reads `BRAIN_*` variables and refuses unsafe combinations at start-up; the Owner's time zone |
| `security.py` | Owner identity (`Tailscale-User-Login`), CSRF (an expired session answers `session_expired`), Content Security Policy |
| `events.py` | The event bus: publish, replay from `Last-Event-ID` (a restart or a gap means "refetch everything"), fan-out to SSE clients |
| `today.py` | Composes Today from the four backends in one response. It holds no figures of its own: tiles and metrics come from `StatusAggregator` |
| `contract/` | Pydantic models for every request and response. The front end's types are generated from these. `version.py` holds the API and event versions |
| `backends/protocols.py` | The four interfaces from spec 6.2, and `Backends`, the bundle of them every route receives |
| `backends/errors.py` | Not found, step-up required, conflict, refused; `app.py` maps them to 404, 403, 409, 422 |
| `backends/mock/` | The mock implementations over one shared `MockWorld`, plus `activity.py`, which keeps the team "working". The gate is `gate.py` plus `gate_step_up.py`, `gate_decisions.py`, `gate_controls.py` and `gate_accounts.py` (connections, voice, security and exports); the engine is `engine.py` plus `engine_work.py` and `engine_accounts.py` (impact before a setting change, predicted versus actual after it). `threads.py` holds the rule that derives a thread's state (spec 15.8.3) |
| `routes/` | One module per area. Each handler is a single backend call |
| `wiring.py` | The only file that names the mocks |

### Swapping in a real backend

Write a class that satisfies the protocol (for example `ApprovalGate`), raise the errors in
`backends/errors.py`, publish `changed` events on the bus when state changes, and construct it in
`wiring.py` in place of the mock. `mypy --strict` checks the protocol match. The rules the mock
applies to settings are in `backends/mock/setting_rules.py` with their own tests, so the real gate
can be held to the same cases.

### Threads and sessions (spec 15.8)

Every piece of Owner-visible work is a thread, and every agent on it runs in a session. Neither
state is stored. `LiveTask.session_state` is computed from the session's recorded facts, and
`backends/mock/threads.py` derives each thread's state from its sessions, its pending Owner
decisions and what its lead recorded, in the order of 15.8.3. Work opens on the Threads view,
Live groups sessions by state with sub-agents under their thread and lead, Today counts blocked
and review-ready threads, and the Directory rolls each employee's status up from its sessions.
A thread that waits on the Owner cannot be resolved, because closing it would hide the decision.

### Built to change (spec 1.2 rule 8; 17.18, design practice 8)

- **One seam per dependency, checked in `make lint`.** On the server, import-linter contracts in
  `pyproject.toml` keep the routes, Today and the contract from importing the mocks: backends are
  reached through `backends/protocols.py`, and only `wiring.py` and `app.py` name an
  implementation. On the front end, ESLint allows `motion/react` only in `src/design/motion.ts`,
  `three` only in `src/components/ActivityField.tsx`, and `fetch` and `EventSource` only in
  `src/api/`. When a real backend brings a vendor SDK, add a `forbidden` contract that names it
  and its adapter module in the same change.
- **Versioned API and events.** The API is mounted at `/api/v1` and the event stream's `hello`
  frame carries `events_version`; both numbers are in `contract/version.py`, which also says
  when to raise one and what a raise must ship with. A front end that meets another events
  version refetches instead of patching its cache.

### Safety rules, and where each is enforced

- **Tightening is one tap, loosening needs a passkey** (7.16 rule 3): the gate decides direction
  and raises `StepUpRequiredError`; the API answers 403 `step_up_required` with a reason; the
  front end's `useAction` shows the passkey sheet and retries with the proof in `X-Step-Up`.
  Proofs are single-use and last two minutes.
- **Hard limits are refused** whatever proof comes with them (422 `refused`).
- **Approvals wait, decisions count down** (rule 8): an approval never approves on timeout and has
  an 8-second undo; a critical decision shows its window and offers Veto.
- **Owner only**: every `/api` request needs the Owner's tailnet login (or the loopback-only dev
  identity) and every state change needs the session's CSRF token.

## Front end: `src/control_center/web/`

| Path | What it is |
| --- | --- |
| `src/api/client.ts` | The only `fetch` caller: CSRF, step-up header, error reasons |
| `src/api/queries.ts` | One read hook per resource. Query key `[0]` equals the server's resource name |
| `src/api/actions.ts` | `useAction`: run a change, step up if asked, toast the result or the reason |
| `src/api/events.ts` | The SSE subscription: refetches on `changed`, patches token rates, transcripts and chat in place, and refetches everything when `hello` names a different server run |
| `src/api/passkey.ts` | The step-up round. `signChallenge` is where real WebAuthn replaces the virtual authenticator |
| `src/api/schema.d.ts` | Generated by `make types`. Never edit |
| `src/design/` | Still Water tokens and base patterns (7.12), status words, layout hook, and `motion.ts`, the only module that imports the animation library |
| `src/components/` | Shared pieces: sheet, toasts, step-up, avatar, activity field, cards, setting control, and the interaction patterns every list uses: `ActionRow`, `ActionCard`, the "…" menu, swipes and hold to confirm ([guide](docs/engineering/interaction-patterns.md)) |
| `src/shell/` | Sidebar, rail and tab bar for the three layouts; global banners; Stop control; the Guide panel, pull down to refresh, and the help menu with its shortcuts |
| `src/pages/` | One file per page, loaded lazily |
| `src/routes.tsx` | Every page with its path, label, icon and badge, in sidebar order |

Data is pushed, not polled: queries never go stale on their own, and the event stream decides
what to refetch. Pages load lazily, and three.js (the activity field) loads only on Today and
Live, which keeps the initial JavaScript at about 160 KB gzipped against a 250 KB budget
(`pnpm size` enforces it). The animation engine is in that initial bundle on purpose: the passkey
and veto sheets must not depend on a second request.

## Platform core: `src/aiplatform/` (Phase 1, spec 24.1)

The root daemons that every later service relies on. They use only the Python standard library,
so the code that enforces controls (all R3, spec 15.4) has no third-party dependency to audit.
Each listens on a Unix socket under `/var/aiplatform/run/` and decides what a caller may do from
the caller's user ID, which the kernel reports and the caller cannot forge (`ipc.peer_uid`).

| Path | What it is |
| --- | --- |
| `ipc.py` | One-JSON-object-per-line Unix-socket server and client, and the peer user ID on macOS (`LOCAL_PEERCRED`) and Linux (`SO_PEERCRED`, for CI) |
| `secrets_broker/` | Spec 10.9, C10. `policy.py` is the whole holder table: a secret named `<namespace>.<name>` goes only to that namespace's accounts. The policy is checked before the keychain is read, so a non-holder cannot tell whether a secret exists. Every read and refusal is audited by name, never by value. `client.py` resolves `secret://` references in memory |
| `audit_logger/` | Spec 10.10, C11. `chain.py` seals each record with the previous record's hash and verifies a log, optionally against an anchor kept off the Mac (a cut tail otherwise verifies clean). `log.py` refuses to extend a chain that does not verify. The write socket names the record's `service` from the peer, not from the caller; the query socket answers only `aiportal` and root, without `args_masked` and `detail`. `python -m aiplatform.audit_logger verify <log> [--anchor SEQ:SHA]` is the daily check |
| `watchdog/` | Spec 12.4. Restarts are read from launchd's run count, so KeepAlive restarts count too; three failed health checks restart a service. Five restarts in ten minutes stop it with `launchctl disable` and `bootout`, record the stop in the status file so a restarted watchdog keeps it stopped, and raise an alert (the audit log and the status file until the gate exists) |
| `task_store/` | Spec 23.1, 23.7, 15.8. The `tasks.db` schema as numbered migrations, with CHECK constraints for the session and thread vocabularies and the 15.8 invariants (one open lead session per thread, thread or run but not both, a sub-agent has a task and never idles). `backup()` is SQLite's online backup |
| `mount_wrapper/` | Spec 5.5. Waits up to 120 s for `/Volumes/Data`, then records the degraded mode and keeps waiting instead of crash-looping; becomes the service once the drive mounts. Minimal while the Mac has no working drive (decision 210) |

`launchd/` holds the three root daemons' property lists and `config/watchdog.json` the services
the watchdog starts with. None of this is installed on the Mac until Phase 0a passes (spec 24.1);
the tests in `tests/aiplatform/` run the Phase 1 exit criteria on real sockets and real processes,
including a second account when the tests run as root.

## Inference: `src/aiplatform/inference/` (Phase 2, spec 24.1, decision 213)

The platform's own layer over a replaceable inference engine (spec 8). Standard library only, like
Phase 1. Until Phase 0a picks an engine and measures this Mac, everything runs on `MockEngine`, a
deterministic stand-in with the sizes and speeds it is given, and the first plan is a placeholder.

| Path | What it is |
| --- | --- |
| `families.py` | Spec 8.2, 8.8.2. The task families with their decode gates, context floors, answer caps and reasoning ceilings; the 42GB pool and the wired-limit values (8.4) |
| `lock.py` | Spec 22.5. `models.lock` written as JSON (a YAML subset). `check()` holds the rules of 8.2 step 5 and 8.3: CONVERSE and EMBED resident, the resident set and every mode S set within 42GB with KV and prompt-cache budgets, REVIEW reusing CODE unless `models.review.independent` is on (then a different family), fallback within 10GB. A lock that fails is refused on load |
| `engine.py` | Spec 8.5. The `Engine` protocol the worker calls (memory limit, load, unload, prefill, generate) and `MockEngine`, which records peak memory |
| `arbiter.py` | Spec 8.3 to 8.5. One mode at a time (L, S, I, B, F). Every target set is sized before anything unloads and refused over 42GB; the engine is also capped at 42GB. Switches into S, I or B are capped per hour (2 by default, hard limit 6); returns to L or F never are. In S, if the resident set does not fit beside the specialist, `fallback` comes too, so Owner chat always has a model. Past `interactive_max_wait_s` the Owner's wait ends the batch window |
| `worker.py` | Spec 8.5, 8.8. Per call: answer cap and reasoning ceiling (stop reason `cap`), the loop guard with one retry (`loop`), cancel and preemption, the context cap and one stream above 32k. Owner chat makes batch streams pause at their next token; batch streams are limited to the plan's count |
| `ledger.py` | Spec 23.3, 8.8.1. `ledger.db` with `entries`, `budgets` and `calls`; a call row has counts and timings only, and `top_signals` takes only signal names |
| `router.py` | Spec 8.5, 9.3, 8.10. Role to family to model (pins first), the five 9.3 cloud rules (rule 1 refuses while cloud is off), and the difficulty router's deterministic rules on local tiers; every attempt is written to `calls` with its nominated and served tier |
| `tokens.py` | Spec 8.8.3, 8.8.6. The prompt prefix order check and the learned task budget |
| `selector/` | Spec 8.2, 8.6. `candidates.py` admission (sources, remote code, format, license, template checksums); `suites.py` deterministic family scorers and pass@k; `bench.py` the benchmark card and `StubBench`; `plan.py` the assignment rules, single-model plan first, the different-family REVIEW alternative, co-residency only after Phase 0a's check, the token settings, and the plan's decision-record body |

Still to do after Phase 0a (spec 27.3, R-28): the real engine adapter, the bench in mode B on
the Mac, the full suite item sets, the first plan and its `models.lock`, and the install.

## Isolation layer: `src/aiplatform/` (Phase 3, spec 24.1)

Everything an agent runs goes through these, and nothing else reaches Docker or the internet.
Standard library only, like Phase 1. Written and tested here; installed on the Mac with
`scripts/phase3/install-isolation.sh` only after Phase 0a passes and Phase 1 is installed (R-30).

| Path | What it is |
| --- | --- |
| `policy/` | Spec 22.2. Loads `policy.yaml` (JSON syntax, which is YAML) and refuses one whose lanes exceed the VM, whose `none` profile allows anything, or that does not deny host execution. `config/policy.yaml` is the template. The gate's settings store takes its ceilings from here |
| `isolation/paths.py` | The data root (`/Volumes/Data` once a drive exists, `/var/aiplatform/data` until then, decision 215) and `contain()`, which canonicalizes a path and refuses `..`, links and mounts that leave a folder |
| `isolation/colima.py` | Renders `colima.yaml` (22.11): mounts only `work/` and `cache/`, never the home folder; a provision script creates the two lane slices with their memory ceilings and CPU weights (8.11.2) and the egress guard (the egress bridge reaches only the proxy on the host; the default bridge reaches nothing). `python -m aiplatform.isolation check` catches drift |
| `docker_api_proxy/` | C13. An allowlist of Docker API calls; `rules.check_create` refuses privileged containers, host namespaces, devices, added capabilities, unconfined profiles, mounts outside `work/` and `cache/` (after resolving links), root users, writable root filesystems and any container without its class's memory, CPUs and lane cgroup. It acts only on containers it created, and refuses exec, attach, archive, build and volumes |
| `egress_proxy/` | C9. CONNECT to 443, or GET and HEAD to 80, only for hosts in the caller's network profile; the name is resolved here and refused if any answer is not a public address; IP literals are refused. Callers prove their profile with a per-container token the tool server registers on the control socket. Every connection is logged with destination, bytes and profile |
| `tool_server/` | C2. `policy_engine.py` (ceiling, never-list, profile, the employee's own list, workspace containment, protected Git and policy paths, agent branches, data class and principals, no network for restricted work, the gate for external actions); `lanes.py` (admission per lane, Owner and interactive first, no lending, the released-services cap); `scratch.py` (per-task copies for personal data, always deleted); `containers.py` (the create body and the runner); `server.py` (MCP over HTTP on 127.0.0.1:8403, every call audited with secrets masked; `fs.*` and `exec.run` are carried out now, other tools answer `not_built`) |

`tests/aiplatform/test_isolation_*.py` run the logic and the three exit criteria against a
stand-in Docker engine and a local echo host. `tests/containment/` is the on-device suite (25.1):
it is skipped here and run on the Mac with `make containment`.

## Approval gate: `src/aiplatform/approval_gate/` (Phase 4, spec 24.1)

The gate (spec 11, C8) runs as `aigate` and keeps `gate.db` (23.2). It is R3 code: its only
third-party dependency is `cryptography` (pinned), for Ed25519 and the passkey signature checks,
because hand-written crypto is the larger risk (decision 216).

| Path | What it is |
| --- | --- |
| `canonical.py` | Canonical JSON and the SHA-256 action hash an approval and its token are bound to |
| `approvals.py` | Requests rendered into cards by the gate; the proof each class needs (11.7); single-use tokens redeemed with a re-hash; the 8 s undo hold, 2 h expiry, 15 min execution window, the 5-an-hour fatigue limit and the no-unchanged-re-request rule |
| `webauthn.py`, `cbor.py` | Passkey registration and assertion checks done by the gate itself: origin, RP ID hash, user present and verified, signature, forward-moving sign count |
| `step_up.py` | Challenges, single-use two-minute proofs (stored hashed), the one-time desk code that enrolls the first passkey, and the desk reset |
| `totp.py` | RFC 6238 codes for Discord step-ups: each code once, five failures in 15 minutes lock for 15 minutes and alert |
| `settings.py` | The settings store and history: tighten in one tap, loosen with a step-up, never past a hard limit; revert one step. Specs come from `config/settings.defaults.yaml`, generated from Brain's fixtures so mock and gate agree; the spend ceilings come from `policy.yaml` through Phase 3's loader |
| `gate.py` | Everything above behind one lock, every request and decision audited; the kill switch; signed control records |
| `server.py`, `client.py` | The socket and its per-account op table: `aiportal` (Brain) decides, changes settings and resumes with a passkey; `aitools` only requests, redeems and stops; root is the desk |
| `__main__.py` | `aigate serve`, and the desk commands `desk-code`, `step-up-reset`, `totp-enroll`, `keys-init`, `stop-all`, `resume-all`, `approve`, `deny` |

`aiplatform/control_records.py` signs and verifies the records; `watchdog/records.py` is the
watchdog's inbox, which accepts only `restart_service` and never the same record twice.

Brain uses the real gate with `BRAIN_BACKENDS=gate` (`backends/gate/bridge.py`): the passkey
step-up, passkeys, settings, the kill switch and restarts go to the gate, and every other gated
action still spends a real proof there; pages whose services come in later phases keep their mock
data. `api/passkey.ts` uses WebAuthn when the gate sends options and the virtual authenticator
otherwise, so the preview and development are unchanged.

## Updates from Brain: `src/aiplatform/release/` (C18, R-37; decision 225)

| Module | What it does |
| --- | --- |
| `descriptor.py` | The release descriptor (commit, installed commit, nonce, time). Its hash is the passkey challenge, so the assertion names the release |
| `impact.py` | Which services a change restarts, by following each service's imports in the new tree, and which paths need the desk |
| `passkeys.py` | The passkeys pinned at the desk (`/etc/aiplatform/release-passkeys.json`) and the applier's own check of an approval |
| `applier.py` | The config applier (root): verifies the gate's record and the passkey, copies the commit from the Owner's clone as a bundle, runs `install.sh --apply-release`, rolls back on a failure |
| `watcher.py` | The update watcher (Owner LaunchAgent): fetches `origin/main` and writes what is waiting for Brain |
| `__main__.py` | `aiapply serve`, `pin-passkeys`, `status`, and `watch` |

The gate's `release_options` and `approve_release` make the challenge and sign the
`install_release` record into `control/release/`, which the watchdog never reads. Brain reads the
watcher's and applier's files through `backends/gate/releases.py` and shows the Updates page and
the "Update ready" banner.

## Front door: `src/aiplatform/pipeline_engine/` (Phase 5, spec 24.1, decision 217)

The part of the pipeline engine (C1) the Owner talks to. Standard library only. Every Owner
message becomes a turn of one thread; the lead answers in the engine's own loop with platform
tools only, and every tool call goes through the Phase 3 tool server.

| Path | What it is |
| --- | --- |
| `store.py` | Spec 15.8. Threads, lead sessions, the transcript (`turns`, a tree for edit and regenerate) and the summaries sessions wake from, in `tasks.db` (migration 2). Each session change re-derives the thread's state in the 15.8.3 order and records it in `thread_events` |
| `lead_loop.py` | Spec 10.3, 15.8.2, 15.8.8. One turn: pick the thread's lead session for the front end's detail level, build the prompt from that thread's branch only, call the model, run its tool calls (a tool not offered is answered "no such tool" and audited), stream the reply, and stop on the Owner's word. Turns of one thread queue; different threads run side by side. Idle sessions hibernate after `hibernate_after_minutes` or past the live-session cap and wake from the summary plus recent turns |
| `detail.py` | Spec 7.9, 15.8.8. Discord detail levels: a restricted thread's Discord turns run in a second session at `summary`, which never sees web turns or titles, only a summary written at its level |
| `tools.py` | Spec 10.3, 14.2. `LEAD_TOOLS` (read-only platform and notes tools, `web.lookup` and `work.propose_resolution`), each lead's identity (profile cut down to those tools), and the handlers registered on the tool server, answering from test data |
| `model.py` | Spec 8.8.3. The lead prompt, most stable section first; `RoutedModel` sends each call through the Phase 2 router (pool, tiers, ledger); `StandInModel` is the deterministic stand-in for the words until R-28 |
| `front_door.py` | Spec 10.3, 22.4, 22.10. The sender and channel checks, repeated inside the engine: the Owner's numeric ID only, no bots, webhooks or direct messages, only channels in `config/channels.yaml` |
| `endpoints.py` | Spec 6.2. The chat endpoints as one-line JSON requests (`aiplatform.ipc`): `chat.*` for Brain's user, `discord.turn` and `work.threads` (`/threads`) for the adapter's; anyone else is refused |
| `standin.py` | The whole engine on the Phase 2 stand-in, for tests and for Brain's `BRAIN_ENGINE=standin` mode (`make standin`) |

In Brain, `backends/engine/chat.py` implements `LeadChat` by calling the endpoints and relaying the
streamed reply onto the event bus, and `backends/engine/status.py` reads the Models page from the
arbiter, `models.lock` and the ledger. The preview and `make dev` stay on the mocks, so the UI and
its mock data are unchanged. `tests/aiplatform/test_front_door.py` is the front-door suite
(`make front-door`).

## Operations: `src/aiplatform/operations/` (Phase 8, spec 24.1, decision 223)

The scheduler, degraded modes, host resource controls, pruning and the external heartbeat.
Standard library only. The scheduler is a root LaunchDaemon (`com.aiplatform.scheduler`) whose
jobs are fixed in code, like the watchdog's actions; the monitor runs inside the watchdog.

| Path | What it is |
| --- | --- |
| `schedule.py` | Spec 12.5. `config/schedule.yaml` (JSON syntax): daily, weekday, Nth-weekday, except-Nth and day-of-month rules in America/Los_Angeles. Refuses a Sunday heavy job in 01:00–03:00 and two heavy jobs that could start in the same minute. A skipped local time runs after the jump; a repeated one runs once |
| `lock.py` | The maintenance lock: an exclusive `flock` with a holder note, seen across processes |
| `scheduler.py`, `store.py` | Spec 12.5, 7.5, 8.11.3. Never overlaps a job; skips paused jobs and, in away mode, maintenance and engineering; waits while a degraded mode holds the job's class (the backup runs anyway after 6 hours); waits up to 60 minutes for the lock, then skips and logs. Runs and skips go to `ops.db` and the audit log. Jobs without a runner are listed as not built |
| `runners.py` | The built jobs: the nightly backup at background priority with the audit-chain check (taking over from the Phase 0 starter LaunchDaemon), pruning and retention, and the first-Sunday restore drill |
| `modes.py` | Spec 12.3. Every degraded mode with its banner and the job classes it pauses; drills set at the desk stay until cleared by hand |
| `resources.py` | Spec 8.11. The thermal ladder (2 minutes to step, 10 calm minutes to unwind one step), disk thresholds and the 200GB development floor, Desk mode's proposal and idle end, and engineering's model-time share from the ledger |
| `sensors.py`, `monitor.py` | The watchdog's readings on macOS and what it does with them each tick: modes, the 75% prune request, and the heartbeat |
| `heartbeat.py` | Spec 12.7. Pings the Healthchecks.io check every 5 minutes with no data, or `/fail` while the gate is down; the URL is the secret `root.heartbeat_url` |
| `prune.py` | Spec 12.6, 13.7. Plans first, then applies only plan entries that still hold |
| `service.py`, `__main__.py` | The scheduler's socket (`ops.sock`, Brain's user and root only) and `python -m aiplatform.operations serve|drill` |

Brain reads them with `BRAIN_OPS=socket` (`backends/ops/`): Schedule, Services, System and
Backups, and the degraded-mode banners. What nothing measures yet stays empty rather than showing
a fixture figure. `tests/aiplatform/test_operations_*.py` and `tests/control_center/test_ops_live.py`
cover the exit criteria that can run off the Mac.

## What is not built yet

- From Phase 4: the Gatekeeper bot, its commands and the `#status` card (Discord is deferred,
  decision 214), the config applier and installer (C18), recovery codes, the secret form's path
  to the broker, and approval cards from real requesters (the tool server and engine send them
  from Phases 3 and 5). See spec 27.3.
- GSAP morphs and the WebGPU renderer from 7.14; motion uses Motion for React and three.js WebGL.
- Statement uploads, connection flows and adding contacts or principals, which need services
  that do not exist yet. Their buttons are present and disabled or link to where they will live.
- Persistent sessions (sessions are in memory; a restart costs one extra request).
- Phase 5 leaves for later: the Assistant bot adapter and its Discord library (OI-13,
  decision 214); the engine as its own daemon with Brain calling its socket and a streaming
  subscription; real model words through the worker (R-28); summaries written by the model;
  routing through Atlas, handoff, the idle check and the work sweep (Phase 9); conversation
  memory in chat (Phase 9); restricted transcripts in the restricted database (Phase 10).
- Phase 3 leaves for later phases: the other tool handlers (Git, web research, browser,
  personal tools) in their phases; the browser profile's TLS termination (6.3); the change-surface
  scanner (10.6); token registration for lead sessions (Phase 5 calls the server in-process); role files replacing
  the profile table (Phase 11); and the measured parts on the Mac (R-30 to R-34).
- Phase 8 leaves for later (spec 27.3, R-49 to R-53): alerts through the gate, pruning by hand
  from Brain with its step-up, service logs, restore points, Docker and Playwright pruning, the
  measured lanes, CPU shares and model-time floor, Desk mode acting on the arbiter, update
  staging, rotation-drive reminders, the Discord half of the banners, and the on-Mac checks.
- Phase 1 leaves for later phases: alerts through the gate, and restarting drive-dependent services in dependency order once a working
  drive exists (spec 27.3, R-26).
