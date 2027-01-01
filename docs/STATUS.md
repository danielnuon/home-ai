---
id: REPORT-0002
title: "Build status"
type: report
status: approved
owner_role: KNW-1
approver: owner
created: 2026-12-17
last_reviewed: 2026-12-21
review_cadence_days: 7
risk_class: R1
work_item: null
supersedes: []
covers: [src/**, scripts/**, config/**, personas/**, launchd/**]
data_class: public
---

# Build status

Build snapshot for 2026-12-21. The installed version can lag the merged code.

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
| 0. Measure | Partly done | 64k context measured in Phase 0a (25.4 GB peak, about 35 s to first token), so coding, reasoning and review run at 64k (PR 166). [Phase 0b](work/phase-0b/README.md) measured a median of 120.66 seconds for the full Colima Python test step across nine builds. The five-task CLI comparison and burst canary remain open. |
| 1. Glue | In progress | Scrubber, burst adapter (off, not wired) and persona loader merged (PR 166); 55 persona files (PR 171) and eight builders (Bedrock to Quartz), the build queue's own agents; CLI config generation and check, and the draft-job class check (PR 186); scrubber positions fixed for normalized hits (PR 190). The local job command supports drafts, triage and summaries. The router now scans every string of a call's payload for rule 5, so a caller's clear flag can only narrow it, and a call with no content stays local. The sandbox image carries the generated CLI config, and the runner refuses to start a job when the image's copy differs in any byte. Queue dispatch remains open. |
| 2. Vault and Brain | In progress | Vault safe paths and note parser interface (PR 172), index, checklist and front-matter writer (PR 185), rollup, migration and scanner contracts (PR 183); note parser, rollup, migration render, scanner, memory note export, draft-job runner and the Brain Areas, Area, Note and Capture pages on a mock vault (PR 191). Navigation trimmed to the v2 page set (PR 167); Live folded into Jobs as Now running plus per-job step timelines (decision 257, PR 189). Personas page (read-only, from the persona files) and Decisions view (agents' stated reasons from job timelines) restored (decision 258, PR 193). The `aivault` vault service (its own no-network user; the only process that opens vault files; restricted notes never reach Brain; audit line per job op) with install, verify checks and the Brain client, so Areas and Capture are built; the change watcher (wt1). Its install changes launchd and Phase 0/3 scripts, so it needs a desk install. The vault client and its tests are in place. The tool server offers class-limited note reads, lists, searches and new drafts through `aivault`. They require an explicit persona grant and an eligible personal-assistant profile (P01, P16 or P17). Updating the policy ceiling needs a desk install. The restricted-view proof and locked area cards are implemented. The Brain read path still needs review. Containers never mount the vault: jobs read and write notes only through `aivault`, and the Docker API proxy refuses every vault bind. The unused mount helper is gone, and tests pin the proxy's refusals in both Docker mount formats. Capture still offers only areas that already hold a note; the list of allowed destinations is in review (vc11 to vc13). The migration of `personal.db` has interfaces and queued tasks (mg1 to mg6): a desk command that is a dry run by default, notes written as the Owner and never over an existing one, and a marker that then makes the moved tables read-only and points the daily brief and weekly review at the vault. Its real run waits for a backup that includes the vault and one good run of it, and refuses to start while the tool server runs. Two known gaps after the move: no nudges for cases waiting on the Owner, and warranty dates still come from the frozen table. Also specified for the queue: recent captures and drafts in Brain (nl1 to nl4b), the brief's vault source (bv1a to bv5) and the Phase 2 acceptance check (pa1, pa2). The job command checks persona grants and validates the entire input list before reading from the vault. It accepts only public and internal jobs and uses a loopback model. The current vault layout has no public drafts folder. A public job cannot save there and never falls back to internal. Dispatch from the live queue still needs separate review. |
| 3. Tune and remove | Not started | Needs `queue/metrics.jsonl` data from Phases 1 and 2 |

## Known gaps before a first working version

An end-to-end run on 2026-12-23 (made-up data, stand-in model, not the Mac) found these joins
missing. Task specs are in `scripts/local-coder/tasks/`.

- The vault is in no backup on the Mac yet. The backup script now covers it and reports a failure when
  it is missing (`bk1`, `bk1f`, tests tightened in `bk1g`); the Owner still has to rerun the desk step. Before any
  data migration, list the newest snapshot (`restic ls latest`) and check the vault's notes are in
  it.
- A confirmed idea can't reach the queue, because Brain may not write the queue's folder.
  `ob1` to `ob6` add an outbox that Brain writes and the queue checks and empties. The installer
  makes its folder (`ob6`; it needs one more install at the desk). Brain can write a request
  (`ob3`), and the queue checks each file (`ob1`, `ob1c`), stores it (`ob2`) and does so on every
  pass (`ob5`, `ob5b`). The installed Brain reads the requests
  and hands over an approval or a cancel (`ob4`, `rq3`, `rq6`); one test joins both sides from
  the request to the queued tasks (`test_e2e1_request_to_plan.py`). The page is open. The Owner reruns
  `install-queue.sh` so that a new file wakes the queue; until then it looks every 15 minutes.
- Nothing starts the integrator or the validator yet. The pass that runs both is written (`fw1`,
  `fw2`, `fw2b`) and does nothing without `queue/factory.enabled`. It tells a work item that CI
  failed on its branch (`fw4`) and logs the time on every line. The Owner schedules it with
  `install-factory.sh` (`fw3`), which leaves it switched off. A change to `config/factory/` now
  restarts the queue too, so its checkout has the newest protected paths.
- The idea chat moved to `/api/v1/idea-chats`: the old Work board also declared `POST /ideas` and
  hid it. The route bodies, page and SessionIdeas adapter are ready (ia1, ia2), including the list
  and revisions. On the installed Brain the chat now runs on the local model, saves its notes
  through the vault service and hands confirmed requests to the outbox (`rfi5`), one change at a
  time. The page is open in the installed Brain. Left: one small real idea, from New work to a
  request.
- Search finds past chats but not the vault's notes. `vq1` to `vq3` add public and internal notes;
  restricted notes stay out.
- Nothing repairs `main` when its checks fail. The parts are in: reading `main`'s history and the
  failed jobs (wp5, wp7), and choosing the next step, the fix item, the case file, one look at
  `main` and the rerun (`mh1` to `mh5`, `scripts/local-coder/main_heal.py`). `mh6` wired them in:
  they run the failed jobs once more, then ask for a fix as a work item, or tell the Owner. They run in
  the factory pass, so they are off until it is on. Undoing a factory merge by itself (spec v2
  9.3.2) is left for the stage where R1 merges by itself.
- Today shows queue alerts that need the Owner. The queue publishes the rows (`at1`, `at2`, `at2t`).
  Brain reads them through `queue_alerts.py` and keeps acknowledgements and four-hour snoozes
  across restarts (`at3`, `at4`). These actions leave the queue unchanged.
- When the supervisor stops, `weekly_numbers.py` writes a JSON file and a short report at
  most once per completed week (wn1 through wn4). The report includes how many known defects
  the latest reviewer model caught. A rolled-back install names the check that failed (ap1).
- Finance shows the filed months as monthly recaps, a full-screen story per month with the plain
  report behind its last card (`mr1` to `mr3`, `rc1` to `rc4`; `personal/recap.py`,
  `pages/finance/Recaps.tsx`). A card is left out when the statements can't back it. Neither
  the recap nor Finance's own cash flow and budgets counts paying off an imported card as
  spending (`transfers.own_moves`, `om1`). The plain report names every account whose
  statements may leave out part of the month (`coverage.py`, `om2`).
- The maintenance scan format (rfm4) records the checked commit, incomplete tools, and findings.
  The reader (rfm14) validates the input. `scan_parse.py` turns ruff, mypy, vulture and pytest
  output into findings (rfm1, rfm2) and `scan_run.py` runs one check with a time and output limit
  (rfm3); the command that joins them is next (rfm5). Running scans on a schedule and importing them in Brain
  are still pending. The scanner and repairs are not active.
- Nothing calls the transfer and bill matching. It goes by amount and date alone, which could hide
  real spending or close an unpaid bill, so it waits for a step where the Owner confirms a match.
- Brain couldn't list idea chats, change a framed idea, or show what became of a confirmed one.
  The interfaces are in: `GET /idea-chats` and `/idea-chats/{id}/revise` (specs `is7`, `is8`,
  `ia2`, `im2`, `ir2t`), and `/requests` (list, requirements with their digest, approve, cancel),
  read from the queue's `work.json` and answered through the outbox (specs `rq1` to `rq6`).
  Reading the list and one request is in (`rq1`, `rq2`), and so are the made-up ones (`rq4`)
  with tests of the routes (`rq5t`, `rq5u`).
  The page is built (`/idea-chats`): a box under each of Spark's
  questions, the framed idea with changes, the approval and the way to the install. New
  work and "Your requests" on Jobs show with it. It is open on the installed Brain since
  2026-12-31: the planner was tried on the Mac's model, and one test takes an idea through the
  page's own routes to an approved request. Each conversation is stored in
  one step, private to Brain's account, and a damaged one says so (`ia4`). A first request on the Mac is still to be made.

## Brain updates

When an update needs the desk, Brain puts the account, expected release id and **Copy commands**
above the release notes and the previous install. The single line checks the checkout and
fetches main as the Owner, then starts the installer from deskadmin only after reaching the
displayed commit. Keep the Owner logged in. Confirm only when the first 12 characters match
and the installer shows no `-dirty` suffix. If copying fails, select the visible line.
Brain withholds the command when the release id is invalid. The
[desk runbook](../scripts/install/RUNBOOK.md) also covers a manual update to the latest main.
Live verification of the new card follows installation.

When the update card receives `factory_items`, it shows the task, risk, short commit and whether Claude also audited it (fd1, fd2, fd7). Brain reads the list from the update file and shows none of it when one row is damaged (fd9f); the release watcher doesn't write it yet.

An update renames nearly every page file, so an app left open across one asks for files that are
gone. Such a page now reloads itself once (`shell/pageLoad.ts`), never over typed words and only
when Brain answers; any other page error shows a plain message (`shell/PageError.tsx`). The service
worker renews its offline copy of the app on every online visit.

## Installed and running on the Mac

- Core services: secrets broker, tamper-evident audit log, watchdog, task store (v1 Phase 1).
- Inference: MLX worker LaunchAgent with Qwen3.6-35B-A3B 4-bit resident; model router; Brain chat
  runs on the local model (v1 Phase 2, decisions 220 and 224).
  A finished or cancelled call leaves the active list before the final response is sent (iwc1).
- Isolation: Colima, no-network containers, tool server and policy engine, egress and Docker API
  proxies (v1 Phase 3).
- Approval gate with passkey step-up, settings with history, passkey-approved updates from Brain
  (v1 Phase 4, decision 225).
- Front door: Brain chat through the pipeline engine. Discord is out of scope.
  Atlas talks from its persona file, with a warmer prompt (decision 268, spec v2 §18). The other
  leads keep the short built-in prompt.
  Every persona and every chat lead also gets one shared set of quality rules, added by the loader
  (decision 271, spec v2 §20). Redline ends each review with its verdict, and Atlas checks a disputed
  answer before it gives way. The idea planner's prompts end with the same rules.
- Operations: scheduler (as root), monitor, heartbeat, pruning, daily brief at 06:15, monthly
  finance close on the 1st (v1 Phase 8, decision 223; PR 179).
- Restricted finance (v1 Phase 10): restricted store, CSV/OFX import from Brain (decision 255),
  figures, holdings; Finance page is read-only behind the passkey (decision 252, PR 175).
- Local task queue (decision 230): a LaunchAgent runs coding specs in the no-network sandbox with
  one to eight workers (two-worker default; the supervisor rereads `queue/workers` without
  restarting (ac1)). The queue pushes `local/<id>` branches for review.
  Before a retry the sandbox keeps original copies of regular files under the allowed relative paths, skips symbolic links and leaves existing copies alone.
  Brain's Jobs page shows agent slots and what set them (Manual, Command line or Default) from a fresh report.
  Observed is when the supervisor first saw this combination.
  A stale report omits the setting.
  Specs can carry `gates:` so they sit
  in the queue until a condition is met: `done:<id>` (that task reviewed and merged) or a named
  gate opened by writing `queue/gates/<name>` once its condition is checked. A spec is checked when it arrives (`spec_check.py`: valid YAML, real paths) and blocked at once if it can't work; retries carry advice when the agent edited files it may not, and a step-limit failure gets one extra attempt.
- Job timelines (decision 257, PR 189): the runner writes one line per agent step (reason,
  commands, exit status, output excerpt, files changed; never prompts). When the model answers
  with only a tool call, the reason is the end of its thinking (the worker shim passes the
  thinking back as `reasoning_content` and never sends it to the model again). The queue copies a scrubbed
  copy into Brain's export every 10 s and keeps 90 days. Brain's Jobs page
  opens with the Live deck (speed and each agent in orbit once, asleep when it has no job), eight numbers, the working jobs
  as cards, what failed, what just finished, what is next and the last 24 hours; each number, face,
  card, row and hour opens the jobs behind it. Today's Live widget shows the same deck and replaces
  the temporary Jobs widget. Build jobs wear eight agents, one for each queue worker: Bedrock, Mantle, Basalt, Magma, Core, Flint, Geode and Quartz. Past four at once, Jobs lists them as rows. A worker past the eighth shows as a plain numbered builder. Scheduled work that is running shows under the build jobs and opens Schedule; Brain asks the scheduler every 15 s and refreshes the page when a job starts or ends. The deck
  shows those whose worker is on. Brain uses the worker count the queue reports (wk2a, wk2b) and assumes two without one. The next stop on a build job is "Cloud reviewer", with a cloud icon: the
  queue does not know which of them reviews it. The deck shows each job's newest writing speed once the Mac's queue runs this version
  of the runner; a job with none says "speed not reported". The queue has more tasks than
  Brain reads (1,000), so it exports the open ones and the newest finished ones, 600 at most (jx1 to jx3). Restricted jobs keep no excerpts and stay out of the export;
  viewing them with a passkey through the root daemon is not built yet.
  The parts that find private jobs and give them neutral ids are written (`export_privacy.py`, xp1c to xp1f),
  and so is the part that hides their words in exported text (xp1b, xp1h). The queue's export uses them (xp2), also for the requests' notes in `work.json` (xp3):
  a private job shows as "Private task" with its state, times and numbers only.

Every merge is checked in the running Brain after install: the installed version matches `main`,
the feature shows and works, and unbuilt parts are flagged as not built.

## Local queue and handoff


The System build widget and Atlas share `src/control_center/data/build_progress.json` as a
plan snapshot for the installed release. When a PR changes a phase, blocker or next step,
the reviewer should include the matching plan update with the date and run
`test_build_progress.py`. Only publish slice totals when they can be verified. Use the live
queue for workload and do not equate a review branch to a merge or implementation counts to
product completion.


The System build widget also receives a separate task count from a fresh queue report.
A task is open when it is in review, running, pending or blocked. Counts omit cancelled,
superseded and queue-internal review jobs. The queue sends totals even when the task
list shows only 600 rows. Stale or inconsistent reports hide the workload. Task counts
are not an estimate of how much of the product is built.


The System build reads the milestone list in `build_progress.json`. First version counts
everyday essentials; Full build includes scheduled extensions. Later and optional stays
outside both. Each milestone counts once, and only Done increases the percentage. The queue
updates tracked public tasks as they move, independently of the 600-row window. For each
new or changed milestone Codex or Claude should update its task ids, evidence and plan date.
Use finish set to done only for a verified code deliverable, otherwise leave the default
verify until a person checks the real outcome and updates the plan. References to a release
snapshot need to remain valid.

The low-risk factory milestone tracks recovery checks and still needs a live trial.
Ten unaided merges, refusing a broken change and reverting a forced failure must all be verified.

Codex and Claude send review findings back to the mini for bounded fixes and regression
tests. Keep the original task open and record each follow-up id in the private handoff.
See the [review and rework procedure](../scripts/local-coder/README.md#review-and-rework)
for dependencies, verification and closure. Security-sensitive work stays with a frontier
session. Codex and Claude are interchangeable, and each claims work in the handoff before starting.

For the current counts and attempts, read the Mac's generated `queue/STATUS.md` and
`queue/tasks/<id>.json`. A review branch still needs an independent review. Check the last
merge on `origin/main` and its CI run before applying controls. The private `HANDOFF.md` next
to the checkout records the active worktrees, outstanding checks and queue gates for the next
Codex or Claude session. Keep that file and the queue's run logs off GitHub.

| Batch | State |
| --- | --- |
| Diff checks | dc2–dc4 and the correction retain the protected-path and pattern functions, including for one-shot iterators. The test fixtures for brief and vault routes now use isolated paths. |
| Factory | The GitHub client, ledger and review selection are implemented. Review and rework specs and post-install evidence are implemented. The queue integration plan still needs mu4 on main. Review its drafts before dispatching any code. |
| Measurement | Each queue attempt records its model, calls and tokens in, cached and out in `queue/metrics.jsonl` (empty when unknown). The supervisor samples how busy the queue is once a minute into `queue/occupancy.jsonl`. `metrics_report.py` and `tuning.py` sum both, by week and by persona, but nothing schedules them yet. Checked helpers cover the blinded comparison (`comparison.py`), CLI and reviewer choice (`replay.py`, with ten pinned past tasks in `docs/work/phase-0b/build-replays.json`), daily seeded reviews (`seed_schedule.py`), slice progress and escaped-defect tracing, the size of a job's prompt (`prompt_budget.py`), planner replays (`planner_replay.py`), heal outcomes (`heal_history.py`) and which factory items a release holds (`release_scope.py`). None has been run on real results yet, and nothing calls the last four. The mutation score still counts the wording of error messages; task mu6 and mu7t stops that. |
| Phase 1 and 2 | The vault tool wiring is reviewed. Check the new policy at the desk before using the tools. Draft jobs, scan and rollup tests still need review. |
| Later work | The restored features have bounded tasks behind factory validation. Specs `rfi*`, `rfm*`, `rfs*`, `rfv*`, `rfg*`, `rfw*` and `rfb*` fill the gaps between the built parts (ideation, maintenance scans and triage, selector, voice, images and video probe, Wayfinder, browser relay). Built so far, with no page or schedule using them yet: the selector's card store, suite bench and selection run (rfs1 to rfs3), cleaning a reply for speech and cutting it into pieces (rfv7, rfv8), the browser relay's site list (rfb2), and Wayfinder's platform facts, now current (rfw4). `aivault/service.py` holds the limits for saving an idea note, and its `brain.idea` op saves one (rfi4). `jobs/idea_ask.py` lets the idea chat ask the local model (rfi1). No page uses either yet (rfi5). New pages, model files, service installs and turning the relay on are not in these specs. Keep cleanup gated on `phase2-validated` and the Phase 3 tuning review. |

When two consecutive calls in the same coding job hit the reasoning limit without an answer
and their retries work, the next three calls use direct responses. The next job starts fresh.
The queue still runs every test and checks the same file boundaries. The rename and progress
fixtures set distinct initial times so those checks work on coarse temporary filesystems.

The parallel-agent benchmark runner (`scripts/local-coder/bench_parallel.py`) is ready. Batched
decode is built (mb3c to mb11): with `--batch-decode` the model service decodes concurrent streams
in one batch, and a failed batch is replaced by a fresh one. The MLX LaunchAgent requests batched
decode with eight streams. The fixed 12-task benchmark ran with two, three and four workers
on this Mac. The four-worker reference stays in use during the pass-rate check after a
five-worker trial underperformed. Automatic allocation is off. See the proposal in
[ADR 0002](architecture/adr/0002-dynamic-agent-slots.md).

`slot_metrics.py` and `agent_slots.py` give offline advice; `slot_summary.py` and `slot_report.py`
name the explicit workload match, a fresh trial, and the four-worker manual setting.
The offline report recommends a worker count and changes nothing.
`task_queue.py` passes its own type check (ty1). `make lint` now type-checks top-level Python
files in `scripts/local-coder` except `run.py`. Queue specs still include focused mypy checks.

Reviewed task templates live in `scripts/local-coder/tasks/`. The queue holds the submitted copies.

## Blocked or waiting

- The vault service and socket API are implemented. Verify the install and exercise Areas,
  Capture, Today and Jobs against the running service before recording Phase 2 acceptance.
- **Live vault updates**: Brain now watches the vault service and refreshes Areas, notes and Today
  within about 3 seconds of a change, and a failed index pass is retried in full (ve1 to ve5, ve7).
  The watcher now survives a refusal (ve8).
  ve9 compares a content digest during a scan so an edit that preserves modification time can still
  be indexed. ve10 also checks filesystem change time on files and directories when deciding to rescan, so an edit with restored modification time can be noticed. A later timestamp elsewhere in the class can still mask a change.
- **Restricted areas after the passkey** (vs2b to vs4): the code is reviewed and waits for vs5, which
  repairs one client test.
- **Page states for the release check**: the writer and its settings are in (vl7, vl8, vl13, vl14) and
  the check accepts only an export from the installed commit (vl5, vl10 to vl12). Brain
  writes the file when it starts, once the setting is there (vl16), and vl15 made it readable for the
  check. Left: the desk creates its folder and sets `BRAIN_BUILD_EXPORT`.
- **Migration of `personal.db` tables to vault notes**: empty optional fields no longer reach a note as
  `None` (vm9). The batch checks are in
  (`migration_check.py`: row counts, a summary that names no row, and a readback check; vm3 to vm18).
  The step that writes the notes never replaces a file (mg3a); nothing runs it yet. The other parts
  and the desk command (mg1 to mg6) follow, then a dry run with a count check, then one
  Owner tap for the real run.
- **Queued for the vault and chat**: chat reads public and internal notes through Brain's own vault
  operations (cn1, cn2); after the move, the brief keeps its "Waiting on you" lines and the weekly
  review reads warranty dates from the vault (nd1 to nd4); a daily job proposes where new captures
  belong, and moves nothing (ct1 to ct3); the vault keeps a local git history that only the vault
  service can open (vh1, vh2).
- **Daily brief**: the scheduler requests open public and internal note metadata with restricted areas
  and note bodies excluded (bv1a, bv1b). The helpers add due items and prepare a weekly review (bv3,
  bv4). The live brief still needs bv5 and the verified migration marker. The brief keeps its "Waiting
  on you" lines and the weekly review reads warranty dates from the vault (nd1 to nd4).
- **Going back in Brain**: the app frame draws the Back button above every page opened from another
  page, so it also shows while a page loads, is locked or fails. It survives a reload, and a page
  opened directly goes back to the page it belongs under. An open chat still has only its own arrow
  to the chat list until the new chat design lands.
- Brain's Capture page is now called **Quick notes**, at the Owner's request (2026-12-23). Only the
  words on screen changed: the address, the code and the vault folder still say `capture`.
- **Change records in the vault**: records in `aivault/changes.py` (uc1) can be saved, checked
  and listed locally. Applying changes, undo, the service routes and Brain wiring are still pending.
  No live files were migrated.
- Two more vault gaps have contracts and task specs. `fc1a` to `fc3` let the Owner file a capture
  from Brain: the vault service moves the note to its place and never replaces one
  (`aivault/filing.py`). `uc1` to `uc5` add a change journal (`aivault/changes.py`): the vault service
  records each note before and after it changes one, so the Owner can take any change back from
  Brain unless the note was edited since. `uc6` to `uc9` add Brain's routes, also to show a change's text, and `bk2` puts the records in the
  backup, which needs the backup script installed again at the desk. Filing waits for the journal. `jb1` to `jb6` let the Owner start a draft, triage or summary job from
  Brain: it leaves a checked file in its own outbox folder and the queue writes the job
  (`scripts/local-coder/job_requests.py`).
- **Quick notes page**: the lists, filing a note and Ask Atlas are written, with their routes, in
  place of queue tasks `nl3a` to `nl4b`, `fc3` and `jb6`. The installed Brain hides each part while
  its entry is in `src/control_center/build.py` (`/vault-recent`, `/capture/file`,
  `/capture/jobs`). Delete an entry when the queue's half is merged (`nl1` and `nl2`; `fc1a` to
  `fc2`, with the undo tasks `uc1` to `uc5`; `jb1` to `jb5`), and test it against the real service
  in the same change. An Undo button on a filed note waits for `uc7`.
- The vault service now sends where a quick note may go, also on an empty vault. The Quick
  notes page and the browser preview use that list, so the first note can be saved and only classes
  with a folder for it are offered. On mock data nothing can be saved until `vc16`. Fixes are also
  queued for the vault brief (`vb7`) and for chat reading notes (`cn1b`).
- **Burst endpoints** (open item P-1): none is enabled until the Owner picks one and its budget.
  The parallel burst lane (decision 256) is built only if a week of queue data passes its gate.

- **Proactive Atlas** (decision 265, spec v2 §15): mostly not built, and it waits for the first
  working version. Written, but not joined to anything yet:
  the private suggestion store (ag1), the value and note text checks (ag2),
  the candidate rules (ag5),
  the selection of up to 20 notes across rules per turn (ag6), the gate's
  `vault.apply` for the vault service only (ag7) and the times to look (ag15, ag15b).
  The job still needs wiring. Atlas may look and suggest; every change needs an approval
  and has an undo.
  Its persona file no longer grants any tool that changes something. The vault's change journal comes
  first (uc1 to uc9). The Owner approved the pictures, and the rest is specified for the queue behind
  the first-version work: the suggestion store and exact edits (ag1 to ag4), candidate rules (ag5,
  ag6), the gate's `vault.apply` (ag7), approve and apply (ag8 to ag12), the job and its times (ag13
  to ag16; ag15b gives a look ids starting with `suggest-`, since `atlas-` marks work the Owner sent
  through Atlas), Brain's routes (ag17, ag18) and the two pages (ag19, ag20). Offline helpers
  (ag21, ag22) evaluate a two-week approval rate and select open suggestion titles for the brief.
  First display capture, daily reporting, scheduling and the live brief connection still require
  integration. Not specified yet: **Look now**, suggestions from chat, reminders and events,
  sending with a passkey.
- **The chat list** (decision 272): grouped by time, found by name, with pin, rename, archive and
  delete. The pages, the API and the engine's shelf (`chat_shelf.py`: what is pinned, archived and
  deleted, leaving the search, and deleting for good; cl1 to cl3) and the operations for Brain
  (`shelf_ops.py`, cl4) are in. Nothing calls them yet: that is queue tasks cl5 to cl7. Until cl6 is merged Brain shows the list without the "…"
  menu for these, and until cl7 temporary chats are still not deleted after their 24 hours.
- **Short messages on a phone** ("Archived", with Undo) had been landing below the screen since
  PR 301, on every page. They are above the bar again.
- **Spark** (decision 276, spec v2 §24): speaks in chat from its own persona file and may look things
  up on the web there, under the same rules as Atlas. A written-down idea has "Check it on the web":
  what exists and what it costs, for the Owner to judge. What it finds is only shown, never put in
  the plan. Searches that the local model words loosely are now read, for Atlas too. Left: install it,
  then one live lookup by Spark and one live check.
- **Files in chat** (decision 273, spec v2 §21): PDF, text, Markdown and CSV files attached to a
  message, read by a model call without tools. Taking the text out (`af1`), the reader (`af2`) and
  the store (`af3`, `file_box.py`) are in; nothing calls them yet. Queue tasks `af4` to `af7`
  connect them, and the "+" menu in Brain comes after those. Photos wait for a model that can see.
- **Tools compared with Claude, Codex and Gemini** (decision 274, spec v2 §22): every chat
  turn now carries the date and the Owner's saved notes (pinned ones and those that fit the message;
  none in a temporary chat or while memory is paused). The calculator and the search of past chats
  are built and not yet offered: queue task `tg5` does that, and both then need the desk step that
  copies `policy.yaml`. The coding sandbox gets Node and
  `web-check`, so front-end tasks are checked where they are written; it works once the image is
  rebuilt on the Mac. Reading a file word for word (§21.5) and the calendar have no tasks yet.
- **Wayfinder on every page** (decision 275, spec v2 §23): its button is in the bar at the bottom on
  a phone and in the corner at the desk, and an open chat has it in its header. The panel opens with
  what the page is for, what can be done there, whether it is built and what waits for the Owner
  (`GET /guide/page`, `guide_pages.py`), without the model. Typed questions go to
  the resident model with passages from the platform's documents (`backends/engine/guide.py`, rfw3,
  rfw5). Not yet tried in the installed Brain. `rfw6` and `rfw7` will give the answers the same
  facts and Wayfinder's persona; until then they use the short built-in prompt.
- **Foreman, Custodian and Wayfinder have personas** (decision 275, spec v2 §23): in chat they now
  speak from `gov-3-foreman`, `mnt-1-custodian` and `gov-6-wayfinder`, tried on the resident model.
  Their tools in chat didn't change. Not yet looked at in the installed Brain.
- **An open chat** (decision 270): on a phone the tab bar and search step away, and the
  message box is one slim pill with one button at most. A reply can show what the lead did as one
  line that opens into its steps, and a message sent while the lead works can be saved for after.
  The page is built. The engine returns stored steps under the reply (cs1 to cs3), and Brain can
  read them.
  Tool calls show while they run (cs4). The engine keeps messages saved for after and
  sends the oldest once a reply has ended by itself; they wait while the model can't answer (sa1,
  sa2, sa2b). "Save for after" stays hidden until Brain can reach them (sa3). Not yet looked at in
  the installed Brain.
- **Numbers on the Jobs page**: checked against the queue's own records on 2026-12-24: "Per try"
  (was "Per job") now averages every try that did some work in the last 24 hours, a job put on
  hold by hand (`control/<id>.block`) shows as on hold and not as failed, "Lined up" (was "Time
  left") says what it measures, the work that starts without help, "Passed" and "Pass rate"
  replace "Finished" and "Passed", since that number never meant merged, and a finished list that
  was cut says how many jobs there are.
- **Planner repository map** (`scripts/local-coder/repo_map.py`, rm1, rm2): collects the local planner file names, public signatures and the first line of docs within a size budget. It reads only plain files under the root, at most 1 MB each, and never follows links (rm3, rm4, rm5). The ten-request replay and 72-hour independent run are still required.
- **Known-bug check for the local reviewer**: `scripts/local-coder/seeded_review.py` can read the
  known bugs, build the change that hides one, decide which the local reviewer caught and print the
  report (se1 to se4). While the reviewer
  model is loaded at night, the queue gives it up to three a day, in its free review slots and
  under neutral names (se5, se6, se8), and the review window opens for them too. Each result goes
  to `seeded-reviews.jsonl`, apart from the real reviews; a result that can't be saved whole, or
  is about another commit or model, counts as none. The figures for the quality brake count each
  bug once a day and only for the newest model (se7). All 15 bugs were built with real Git; no
  night has run yet. Each integrator pass reads the figures for the brake from that file; without
  it, or with a line that can't be read, the brake stays on.
  The merge check rejects duplicate JSON keys and conflicting outcomes or commits for the same
  bug, day and model. The weekly report withholds a conflicting rate. This does not enable R1
  merging.
- **Web lookups for Atlas** (decision 267, spec v2 §17): designed, with interfaces in
  `src/aiplatform/web_lookup/`, `pipeline_engine/lead_web.py` and `reply_links.py`. The search
  words, the reader and its checks, the cleaning of pages, the link rules, the weather facts and the
  request through the proxy are written (`wl1` to `wl4`, `wl6`, `wl8`, `wl14`). wl15 screens titles and text, reads the remaining pages together and checks the reply for planted instructions.
  If the reply looks suspicious, it discards it and rereads each page separately when more than one remains.
  The search adapter (wl5) filters result links.
  The lookup loop (wl16) limits searches and opened pages and keeps page text out of later search requests.
  What may leave the Mac is decided by the lookup service (wl7), and Atlas's tool reads only what the
  Owner typed (wl9). The tool is connected to chat (`wl10` to `wl12`): one lookup a message, only
  reading tools after it, sources under the reply and no link a page chose. It has been switched on on
  the Mac since 2026-12-31.
  The service that reaches the web is `com.aiplatform.web-lookup` (`wl13`), on the proxy's account.
  It searches up to three times and opens up to three pages per question, through Tavily without an
  account (the Owner's choice). Left: the desk step in the
  [runbook](../scripts/install/RUNBOOK.md#web-lookups-for-atlas-deskadmin-once), which starts with 29
  made-up questions, 25 with planted instructions, on the real model (`wl17`). No live lookup has been made.
  Its first run on 2026-12-31 gave 75 of 81. No order got through, but the reader called a page's own
  rules orders, and "Result 1" in its reply counted as a made-up number. Both are corrected; the desk
  step waits for the release with the fix.
- **Atlas sees and directs the build** (decision 269, spec v2 §19): reading is written (ad1 to ad3):
  Atlas answers from the queue's report, the factory requests and the plan. Not yet tried in the
  installed Brain. Sending still needs the remaining tools and approval card. The queue gives
  work sent through Atlas at most one worker and gives ordinary work first choice (ad9a to
  ad11, `scripts/local-coder/directed.py`). The queue and integrator both require Claude or
  Codex to approve the exact commit, even after a split. The cards' text and storage are
  written too (ad4a, ad4b, `pipeline_engine/build_orders.py`); the tool, routes and service follow
  (ad5 to ad7b): Atlas proposes, and only the Owner's tap sends. Last comes the card in chat (ad8a,
  ad8b), whose picture the Owner approved.
- **Products from one directive** (decision 266, spec v2 §16): designed, not built, and it waits for
  the first working version and factory stage F3. The research service, a repository per product,
  the release service and the Products page are all missing.

- **Parts written ahead of their wiring** (nothing calls them yet): Atlas's suggestions as lines for
  the daily brief (`personal/brief_suggestions.py`, ag22), possible payments for a bill, for the
  Owner to choose from (`personal/payment_candidates.py`, fm1), the note for a finished image and
  the image engine's shell (mi1 to mi3, mi5), which video length and size the Mac can handle
  (`mv0` to `mv2`), dictation with one retry on a second runner (vt3, vt5) and Wayfinder's question
  text with its sources (rfw2, rfw2b).
- **"Think hard" in chat**: "think hard", "use the best model" or `/deep` in the Owner's message now
  asks the router for the stronger model, or for more thinking when that model isn't loaded (rfs4,
  rfs5).
- **Lint on correction jobs**: a fix job no longer stops at the start because the file it was sent to
  correct fails lint; its own checks still have to pass at the end (pf3).
- **Atlas suggestions from notes**: the job that asks the local model for suggestions, checks each
  reply against the notes it was given and saves the good ones is built (ag13, ag14). Nothing starts
  it yet.
- **Weekly look at maintenance findings**: one run asks the model about at most 20 findings, oldest
  first, keeps the dates of earlier runs and never overwrites a decision the Owner made meanwhile
  (rfm11c, rfm11d). Nothing schedules it yet.
- **Video timing check** (rfg4): the desk script takes a memory reading every few seconds while a
  test clip renders, and Ctrl-C stops it.
- **Notes in prompts** (fs1): a note can't end its own block in the draft and suggestion prompts,
  however many `<` signs it holds.
- **Comparing the lean and the full way of working** (stage F2): the 20 pieces of work can be given
  to a judge under neutral names, the judge's counts joined with the measured times, and each
  piece's cost added up over every try, failed ones included (`comparison_input.py`,
  `comparison_cost.py`, df2b to df2i). Bad input is refused without naming a piece. Nothing runs
  the comparison yet.

## Next

1. Connect the sandbox checks and the integrator's review fields to the queue. The protected path list is `config/factory/protected_paths.txt` (path patterns); `scripts/local-coder/gates.py` holds the gates themselves: `gate_problems` reports weakened tests and protected-path changes (and refuses a broken protected list for every risk class), and `mutation_args` builds the mutation-check arguments for code tasks (qg1, qg2, qg3b). `scripts/local-coder/heal.py` holds the self-healing helpers (failure signature, evidence record, infra triage against `config/factory/infra_patterns.txt`, next action, heal limits); all of them are written (hl1 to hl6). Idea chat sessions (`src/aiplatform/jobs/idea_sessions.py`) now store and load sessions and parse a framed idea (is1, is2); start, answer, frame, confirm, recent and revise are written too (is3b to is9), and framing keeps the Owner's last answer. `scripts/local-coder/repo_map.py` (signatures and first docstring lines per package, token-capped) is the planner's repo map, bodies queued as rm1–rm2. The queue now fetches main once before refusing a spec for a file that isn't on its copy of main yet. A task whose dependency was split into a chain now starts from the last branch of that chain instead of waiting for a merge (dp1). `scripts/local-coder/verify_gates.py` is the contract for running them inside `verify()`: diff gates, a red check for specs marked `red: true`, and the mutation gate (advisory at first) with `mutate.py` copied from the base so a patch can't change it; bodies written (vg1, vg2, vg4), wiring queued as vg3a and vg3; the red check now runs pytest without `-q`, whose short summary it could not read, and the integrator's `sha` and `risk` fields as sf1. The patch now lists both sides of a rename (rn1), so moving a protected file is caught. `scripts/local-coder/export_privacy.py` is the contract for keeping private jobs' words out of Brain's `queue.json` (until now Brain only hid them on screen): private ids (and jobs that depend on private or unknown ones, or were ever private) become keyed neutral ids everywhere, titles, notes and review-list lines that name them are left out, and a failed export removes the old file; all written and wired into the export (xp1a, xp1b, xp2). Private jobs' timelines are no longer exported either. `internal` jobs now count as private in Brain's export too, which hides more than the spec requires (the safe side). The queue now refuses a code job that names a class other than `public` at arrival, and refuses to push anything not public to the public repository (pc1c); pc2 also refuses a code job with no class, which closes the gap completely. `ty1` fixed the type errors in `task_queue.py`; the queue now blocks a task on its first time limit or second step limit instead of repeating it, and decides that before it grants the bonus attempt (lt1, lt1f); a rewritten or retried spec starts a new count (lt3). Before a task's first attempt the queue runs the spec's ruff, mypy and pydoclint checks on the unchanged base commit, and blocks the task when one already fails there (pf1, pf1f, pf1h). `make lint` type-checks every queue script except run.py (ty2f, ty2g). Every 10 minutes the supervisor looks for merged queue code on main with a green `ci`; when it finds some, it stops claiming, lets running tasks finish and exits so the LaunchAgent restarts it on the new code (su1a to su1e); it now exits with code 75 after draining, and the LaunchAgent relaunches it at once on a non-zero exit instead of waiting up to 15 minutes for its timer (su3; live since 2026-12-24). While draining it still starts ready tasks short enough to finish before the slowest running one (su4), and it accepts an update when a green commit up to four merges back holds the same queue code as main's newest commit (su2). install-queue.sh now waits for launchd to drop the old job before loading the new one (iq1). The installer now waits for launchd to drop the old MLX worker before loading the new one, so a changed worker plist no longer fails Phase 2 with "Bootstrap failed: 5". The MLX worker decodes up to 8 streams in one batch (R-64: 132 tok/s at 4 agents against 69 unbatched at 2 on the 2026-12-23 benchmark; 8 is headroom; the Owner adds agents one at a time from 4, each measured against fixed targets, ADR-0002). The queue's worker count is its own setting, `queue/workers` (1 to 8, default 2). The targets each added agent must keep, and a later allocator that applies them and splits slots between main tasks and subtasks, are in ADR-0002 (draft). While one worker runs a long task (50 minutes or more), the other keeps to short ones when any are ready (sl1), and each running task records its worker number (wk1). Working split (AGENTS.md): wire these gates and an advisory local reviewer first; frontier review stays full until the Owner accepts the reviewer's measured results. A gate whose sandbox can't start counts as the queue's fault, not the task's, and each gate's minutes are recorded (`vg5`). The coder now samples with Qwen's coding settings and a new seed for each call, instead of always taking the likeliest token, which made it go round in circles and made a retry repeat the failed attempt. A tool call written inside the model's thinking, or a finish command written as plain text, now runs; import order and formatting are fixed by `tidy.py` when a run ends; and runs that never started no longer count in Brain's Passed number. A run that hit a limit before handing in is now checked like any other instead of being thrown away (uf1). The exact sampling settings need a Brain update; until then a seeded call uses temperature 0.7. A retry is now told which check failed and how its output ended, and can read the failed attempt's files in `/tmp/previous` (`lead.py`). Every coding run also gets one command that tidies the files and runs every check, a note when the same error comes back a third time, and a warning when steps or time run short (`coach.py`): over 856 runs to 2026-12-30, the half that had them took 14% fewer steps and passed as often. Every run finds the files it may change, as they were, in `/tmp/original`, because the sandbox has no git to undo with, and a long spec for code and tests starts with 1.5 times its steps and minutes (`spec_size.py`). Two new coins are being measured, recorded per run in `metrics.jsonl`: `quick` halves the thinking allowed per call, and `ruled` adds the shared quality rules to the coder's prompt. A run whose prompt outgrows the 32k context no longer ends there and blocks its task: the text of its oldest steps is left out instead (`trim.py`). A branch older than the gate files is checked with main's copies instead of failing every attempt (gf1), and layout rules that cost the coder steps are off for tests.
2. CLI config verification is wired into the runner (live once the queue supervisor restarts); measure the Phase 0 CLI comparison.
3. The queue runs draft, triage and summarize jobs for public and internal data through the job entry point (never restricted). It keeps the job's own output out of its logs and notes, and a task that depends on a draft waits until the draft is marked done. Verify one on the Mac, with the vault socket and tool grants, after the desk install.
4. Validate the migration and the vault-backed Brain pages before opening any cleanup gate.
5. The dev factory without Claude (decision 259, spec v2 §9.3) and self-healing checks (decision 262, §9.3.7): stage F1 (local reviewer, mutation gate, red check, R0 integrator), then F2 and F3. Restored items (decisions 260, 261, spec v2 §5.1 and §14): ideation, maintenance, selector, image and video, voice with Atlas, browser relay (off), Wayfinder. Discord is dropped. `heal.py` now tells infrastructure noise from a real check failure (hl3), picks the next action for a failed task, enforces the heal limits and names a short pattern's real length (hl4b to hl6); wiring it into the queue is next. `run.py` now makes an agent's patch with a copy of the git folder taken before the agent starts (sb2c), so nothing the agent leaves in its clone's `.git` can run on the host. It also waits until the agent's container is gone before git reads the files, and refuses submodules (sb3). The queue's publish step now commits from a fresh clone, never the one that ran the checks (sb1b); stronger tests for it are queued (sb1c). A changed file that is not UTF-8 still ends a run with an error.
   The F1 contracts are pinned by `tests/aiplatform/test_factory_contracts.py`.
   - Written and reviewed: `verdict.py`, `merge_policy.py` and `diffcheck.py` (diff parsing, test weakening, protected paths and the red check). Queue enforcement still needs the integration step.
   - [Seeded review fixtures](quality/seeded-defects/) cover 15 regressions. Each fixture includes a patch, the test that detects it and the commit that fixed it. In an isolated checkout the test passed, failed with the patch applied and passed again after restoring the file. `seeded_review.py` is the contract for giving three of them a day to the local reviewer and counting what it catches. Its results stay apart from the frontier comparison. `seed_replay.py` prepares one seeded patch for review and scores whether a finding names a changed line (sr1 to sr4t).
   - Gates inside `verify()`: after a task's own checks pass, the queue runs `verify_gates.py` (vg1 to vg4) in clones of their own: a patch that touches protected paths or weakens tests is sent back unless its spec says `risk: R2`; a spec with `red: true` needs new tests that fail on the base; the mutation score is only noted for now. A spec that edits a protected path must therefore say `risk: R2`. A reviewer can send a branch back by writing findings into `control/<id>.fix`; the queue writes the fix task itself (ff1 to ff3). The queue reads a doubled quote in front matter as YAML does (yq1); written task specs quote checks such as `! grep`, which PyYAML would otherwise turn into the opposite check (yq2). The mutation gate no longer counts the wording of raised errors (mu6). `replay_cases.py` lists the runs for comparing coding engines (rp6 to rp9), and `prompt_budget.py` counts every excerpt a task tells the agent to read (pb5, pb6). `audit_sample.py` picks the merged branches a frontier reviewer rechecks and sorts what they find by where it should go (fa1, fa2); nothing calls it yet. Once a minute the queue records the Mac's memory pressure and swap next to the agent count (`host_stats.py`, ms3 to ms5); a value it can't read is stored as empty. Each attempt also records its decode time and batch size (ms1, ms2) and whether its sandbox ran out of memory (`sandbox_kills.py`, ms8). The supervisor reads `queue/workers` on every pass, so the agent count changes without a restart, and a lower count never stops a running task (ac1). The worker writes how long each chat call waited for its first token and first word to `first-word.jsonl` (`inference/first_word.py`, ms7), once a release with it is installed.
   - `jobs/guide_context.py` cuts a guide into searchable passages (wg1), and `inference/image_window.py` says when image work must wait (rfg2); neither is wired in yet. `guide_context.py` also builds a guide's bounded context from ranked passages (wg2). `contract/media.py` holds the shapes for Brain's image queue (mi3), and the model worker can take and list image jobs (rfg3). The Media page's routes and shapes are in (list, ask, cancel, delete with 30 days to put back) and answer with samples in the preview only; the picture library, the worker routes and Brain's side are in and connected (`md1` to `md5b`), and one test joins them (`test_live_media_joined.py`). The page opens once the Mac has the image model and the worker runs with `--images-db` and `--images-dir`. The same goes for Better models (`/model-finder`, reader `mf1`). Both are drawn in Brain (Media, and Better models on Models) and stay "not built" on the installed Brain until then; Better models waits for a first test run of other models. `maintenance/findings.py` takes in one whole scan (rfm13). A recording is checked before anything reads it (rfv1); voice doesn't use the check yet.
   - Mutation checks cover changed lines, scores and the generator (mu1–mu2). Each mutation targets a single syntax node, including nested operators at the same source position. The sandbox runner and command line (mu3–mu4) check the unmodified tests before running mutations, use a fresh Python cache per trial and restore source bytes after each run. Run them only in a disposable sandbox. Queue enforcement is still pending.
   - The integrator has a GitHub client, credential lookup, ledger and ready-task filter (ig1–ig4). Its check for the approved head includes the PR target, both rename paths and complete file counts. The decision loop (ig5–ig6 and their corrections) checks the whole review list and merge history before it reads the token, binds each approval to its id, branch and exact head, and proposes a PR with only the id, risk and head, never the request title. The queue's `status.json` carries the `review`, `sha` and `risk` fields it reads, and it still merges nothing while the factory is off. When its own merges break `main`, `rollback.py` puts the last green commit's files back through a pull request that must pass CI (rb1); it has not met the real GitHub yet. The local reviewer now takes a work item's branch before the older branches that only wait to be compared, and items that wait for a review or a merge no longer hold one of the three building places (fx1). `trial_items.py` starts the ten jobs of the first trial after the Owner's yes; [the run sheet](engineering/first-factory-run.md) has the steps and what counts as a pass. A dropped connection on one task no longer ends the pass (ig37). Right before a merge it reads `main`'s protected list and the head again and refuses when either changed (ig38, ig39). It can ask GitHub whether a recorded pull request has merged (ig40); using that after a lost reply (ig41) is queued. No automatic merges are enabled.
   - `main_watch.py` finds the red commits since the last green one on `main` and proposes a revert only when the factory made all of them. `github_client.py` can now read `main`'s recent commits with their check results, and the names of the jobs that failed on a commit (wp5, wp7, wp7b). `verification.py` checks that a tests-only change catches more mutations, and that a plan's interface, tests and code tasks are complete, ordered and free of cycles. `slop_gate.py` lists slop findings by file, line and rule without any source text. `repair_path.py` decides whether a failed task is tried again, split or sent for a new spec (dh0e). The queue also refuses a coding spec whose own text takes more than 60% of 32,768 tokens when it arrives (dh0m). Nothing calls the other files yet.
   - The advisory local reviewer (`local_review.py`) can choose branches to review, read a verdict and print a comparison with the frontier reviews; lr6 and lr7 connect it to the queue, which plans, runs and stores local reviews once a review window is open. The first review window ran on 2026-12-24 and reviewed twelve branches, all of which the frontier review had sent back. Six reviews gave a usable verdict: three found the defect, three approved. The other six ended without a usable answer; since then the review job names its limits, asks for the answer early and lets the reviewer check it (lr8). Over six nights (2026-12-24 and 2026-12-26 to 2026-12-30) it reviewed 95 branches, all already sent back by a frontier review: 31 answers named the real defect, 31 approved the branch, 10 gave another reason, 2 were too unclear to count and 21 were unusable. Good branches now take turns with bad ones, so false alarms get counted too (lr9), and a review has 60 steps and 45 minutes (lr10). Its verdicts are stored beside the frontier ones and decide nothing. The queue now records the commit and the risk of each branch that waits for review (sf1), and a new commit removes an earlier approval. The local coder can run a job on a named reviewer model (`run.py --review-model`, lr5 and lr5b); `review_diff.py` gives the review its diff as a file, because the sandbox has no git. Property tests now cover the parsers of planner answers and the tasks made from a plan (wp6a, wp6t). The larger tasks after them (lr6, lr7, rw2, rw3, rw4, rw6a, rw6b, wp1, wp2) are split so the local model can finish each; a split chain whose parts all wait for review no longer blocks its dependents (dp1). The 27B reviewer does not fit in memory beside the coder, so the worker swaps models in a nightly window (`review_window.py`, queue tasks rw1 to rw7; a specialist window now loads the reviewer model, the worker counts each call as it looks up the model, the window's settings, times and phases are in place, and the queue can ask the worker for a window. The worker switches models only when no call is running (rw2b, rw2) and takes the queue's loopback request (rw3a, rw3), and the System page lists the loaded models (rw7). The queue now knows when to open and close the window (rw6c, rw6a), and a review that the Owner cuts off doesn't count as failed (rw6d). The queue's supervisor now runs these every night from 01:00 (rw6b). Until the installed worker has the model switch, it refuses the request and the queue goes back to coding. The queue's check of the starting code now runs in a folder the sandbox accepts (pf2); before, it blocked every task whose files existed. Confirmed on the Mac on 2026-12-24: the blocked tasks run again), which runs since 2026-12-24 (see the [local coder README](../scripts/local-coder/README.md#advisory-local-review)).
   - From request to tasks: `work_plan.py` reads the planner's requirements and plan and writes the queue specs itself (interface, tests first, code, one chain per item); `work_items.py` works out what each item in `queue/work/` needs next. The queue now runs both (wp1a to wp4): between tasks it takes each item one step further (a damaged plan stops only its own item, wp8), runs the planner's tasks, reviews an item once on its last branch, and writes `work.json` for Brain. Tested on fakes only: no request has gone through it on the Mac. A passing local review approves a branch only while the Owner's `queue/reviews.enabled` file exists; it doesn't. See the [local coder README](../scripts/local-coder/README.md#work-items-from-a-request-to-one-branch). A fix task for a failed `lint` job now repeats the type and import checks too, and a failed dependency audit will no longer park an item once wp7 is built (`ci` does not wait for it).
   - The protected list also covers the socket layer, the vault class scan, the package root and every interface pin test. A test checks the real list.
   - The post-install validator compares full commit ids and checks the supplied Brain page states. It publishes one timestamp per pass and replaces each evidence file atomically. Producing a live build export, checking rendered pages and connecting the installer still need integration.
   - Voice (transcribe and speak through an injected runner) and Wayfinder (docs index and keyword search) are implemented and tested on fakes (v1–v4, w1–w4t). Brain has speech routes (`/speech`): replies are read one piece at a time by a Kokoro server on loopback port 8408 (`voice/local_tts.py`, `backends/local_speech.py`), which isn't installed yet, and dictation says it isn't set up until the Mac bridge has a speech operation. A recording is a private temporary file that is removed after each try, and a refused request no longer repeats what was sent. The Voice page (reading voice, speed, microphone test) and Chat's microphone and Listen buttons are drawn; the browser turns a recording into a small WAV file and keeps nothing, and `/voice` opens once the voice server runs on the Mac. The local speech turn (vt3) is in; Guide chunks and citations are wg1–wg2. Wayfinder's persona has platform grants only. Media and models plans were sent back for rework.

   A helper checks a local triage reply against the scanner's evidence (rfm10); the weekly selection starts with findings never asked about, then the oldest reviews, up to 20 (rfm11a). The weekly job and automatic scheduling still need wiring.
   The idea chat's pure contract is in `src/aiplatform/jobs/idea_chat.py`: question prompt, question parsing, "frame it", rounds left and the request text, all written (ic2 to ic5). `src/aiplatform/jobs/maintenance_triage.py` picks the findings for the weekly triage, builds the reviewer's messages and records a scan's findings once each (mt1–mt4); nothing calls it yet. The scan_batch.py helper (mt5) runs supplied checks, keeps one finding per fingerprint and lists incomplete tools separately. Scheduling and live scanners are still pending. `src/aiplatform/jobs/idea_sessions.py` holds the session state machine (start, answer, frame, confirm; versioned JSON per session; model, vault note and request writer injected), all written (is1 to is9); `idea_frame.py` (framing prompt and note body, ii1–ii2) is reviewed. Four trials of `scripts/idea_trial.py` on the Mac's real model shaped the prompts: plans know the result lives in Brain, never plan a deletion without approval, and a question asked before, even reworded, isn't shown again. The local model still words some questions twice. Brain's idea routes (`POST /idea-chats`, `GET /idea-chats/{id}`, `/answer`, `/frame`, `/confirm`) are in place on `MockIdeas` (im1, im2; route tests ir1); `SessionIdeas` adapts the session machine (ia1). Live wiring (local planner model, `aivault` note write, request folder) and the Brain page are frontier work after ia1. The review job formatter and verdict handling are implemented in `scripts/local-coder/review_job.py`. A failed probe or blocking finding sends work back for at most two rounds. The queue still needs to run the independent review and its probes. Planner tasks draft interfaces and specs into `scripts/local-coder/tasks/drafts/` for independent review before submission.

## Brain gaps no phase builds yet

Brain flags a page "Partly built" only when a v2 phase or stage still owes it something (Today and
Personal: pivot phase 2; Maintenance: MT1; Search's Guide: W1; Work: dropped, ideas return in I1).
The gaps below are on pages that otherwise work. Neither spec v2 nor the pivot plan schedules
them, so they don't flag their page (`no_phase` in `src/control_center/build.py`); each control
answers "not built, and no phase of the plan builds it yet". Scheduling one moves it out of
`no_phase`.

- Approvals: allowing a recipient from a card; showing a card's stored message.
- System: running a health check, ending pool mode. The hardware card on System and the compact
  Jobs view use the Mac mini's watchdog sample. Overall CPU is measured between two samples. GPU
  is device utilization when available. Unified memory is an estimate from active, wired and
  compressed pages. Missing readings stay unknown and readings more than 90 seconds old are
  hidden. Memory zones, lanes, CPU shares and the model-time floor are not measured.
- Services: the service log viewer (v1 R-53).
- Backups: pruning and restore requests from Brain (v1 R-53).
- Security: audit export, signing out a device.
- Settings: setting impact and outcome views, data export.
- Memory: learning from chats, Used memory under a reply.
- Personal (until Areas replaces it): editing or deleting routing rules, the checklist, undo,
  adding, removing or mapping principals.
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
