# Working on home-ai (for AI assistants and new contributors)

Read this first, then [docs/STATUS.md](docs/STATUS.md) for where the build stands and
[docs/spec/build-spec-v2.md](docs/spec/build-spec-v2.md) for what is being built.

## What this is

A private AI platform on one Mac mini (M5 Pro, 64 GB) for one person, called **the Owner** in
every document. It keeps the Owner's life and project data in one place, runs one or two AI jobs at
a time on local models, and keeps private data compartmentalized: untrusted input never steers an
agent that can see private data, nothing leaves the Mac unless its data class allows it, and writes
or external actions wait for the Owner's approval.

**Brain** is the command center: a web app (FastAPI server plus React front end) reached over
Tailscale.

## Architecture in one screen

```
Owner (phone / desk) ── Tailscale ──▶ Brain (src/control_center/, 127.0.0.1:8406)
                                         ▼
  Security and routing glue (src/aiplatform/): approval gate (passkey/TOTP), policy engine and
  tool server (the only MCP surface), model router by data class (+ scrubber, burst adapter),
  persona loader, job queue, audit log, secrets broker
        ▼                         ▼                              ▼
  mlx-lm worker (host)     Colima VM: no-network          Vault (Markdown by data class)
  Qwen3.6-35B-A3B          coding sandbox + CI gate       + SQLite (finance, audit, queue, gate)
  Egress proxy: the only way out of the Mac
```

- **Data classes** (spec v2 §4.1): `restricted` (finance, health, rental, credentials: local
  model only, never leaves the Mac), `internal` (private notes and projects), `public` (this repo,
  open-source work), and `untrusted` inbox content, read only by a tool-less reader.
- **Tiers** (§4.2): read and draft follow a persona's grant; local writes need an approval card;
  anything external or irreversible needs a passkey step-up bound to the exact action.
- **Personas** (§6): `personas/<id>.md`, front matter (class, tool grants, model, context cap)
  plus a prompt. The tool server enforces grants; a prompt can never widen them.
- **Frozen code**: `src/aiplatform/development/`, `ideation/`, `maintenance/` and the
  `pipeline_engine/work_item_*` files belong to the old Phases 11 to 15. Don't extend them; they
  are removed at the end of pivot Phase 3. `development/slop_check.py` stays.

Module-level detail: [ARCHITECTURE.md](ARCHITECTURE.md) (written for v1; the module sections
still describe what is built). Decisions are numbered (for example "decision 251") and recorded in
the private spec; the ones that shape v2 are summarized in the v2 spec §12.

## How work gets done

1. **Specs, then code.** Codex or Claude plans the interface and writes a task spec
   (`scripts/local-coder/TASK_TEMPLATE.md`): one function or about 10 tests, 1 to 3 allowed files,
   checks that run offline, files to read given as line ranges.
2. **The local queue builds it.** Specs dropped in the Mac's `queue/inbox/` run without any chat
   session: `scripts/local-coder/task_queue.py` (a LaunchAgent, 1 to 8 workers, falls back to two) runs mini-swe-agent
   with the local model in a no-network container, re-runs the spec's checks in a fresh sandbox
   and pushes a `local/<id>` branch. `depends_on` chains tasks; `replaces:` splits a failed spec.
   Control files `done|retry|block|cancel|split|fix` steer it. See
   [scripts/local-coder/README.md](scripts/local-coder/README.md).
3. **Return findings to the mini.** Codex and Claude plan and independently review. Send
   corrections to the Mac queue, including small fixes, lint failures, missing regression
   tests and surviving mutations. Keep the original task open. Give the new task a fresh id,
   the right branch dependency, the failing case and a check that proves the fix. Split work
   that exceeds the local model's limits. Do not patch and approve your own correction.
4. **Verify and merge in batches.** Review the actual returned diff against refreshed
   `origin/main`. Run the spec checks, `make lint`, `pytest tests/aiplatform tests/control_center`
   and mutation checks for changed logic. Merge only with Owner authorization and green
   GitHub `ci`. Verify the merge and main CI before marking each included task done.
   Installation and live verification are separate steps.

Codex and Claude are interchangeable frontier reviewers: whatever one can do, the other can.
Neither owns any area by name. A frontier session (not the mini) keeps design,
security-sensitive implementation and final review. This includes approval, secrets,
isolation, egress, scrubber, burst, vault access and outside-input parsing. For these
boundaries, delegate synthetic tests to the mini. Claim the work and record any unresolved
decision in the private handoff so the next session can pick it up. The mini handles
ordinary implementation, tests, documentation and rework.

### Working split (agreed 2026-12-22)

Review, not the local model, is the bottleneck: finished branches pile up and their dependents
wait. So the split moves the first review pass to the mini, in two stages.

**Now (until the Owner accepts the local reviewer's results):**
- The frontier session (Codex or Claude) writes a short design and the interface stub for each
  feature; the mini's planner turns it into task specs; the frontier session checks those specs
  before they are queued. Planner drafts are reviewed like code: several were rejected so far.
- First priority on the mini: the queue's automatic gates (`scripts/local-coder/gates.py`, red
  check, test-weakening and protected-path checks from `config/factory/protected_paths.txt`,
  mutation gate) wired into `verify()`, then the local reviewer job (`review_job.py`, a different
  model from the coder) running in **advisory mode** on waiting branches. Record its verdict next
  to the frontier verdict for every reviewed task so its catches and misses can be counted.
- The frontier session still does the full review of every branch.

**After the Owner accepts the numbers (not before):**
- Security, private or restricted data, outside-input parsing, protected paths: full frontier
  review, always.
- Ordinary features: one frontier review per finished feature, not per task.
- Tests and docs: a frontier sample of about one in five; the local gates and reviewer carry the
  rest.

**Codex and Claude:** one leads at a time; the other takes over when a usage limit hits, from the
private handoff alone. Both review the same change only for security work. The lead updates the
handoff at the end of every work batch, not only when switching, because a limit can stop a
session without warning.

**Work sent through Atlas** (decision 269, spec v2 §19): its task ids start with `atlas-`; use that
prefix for nothing else. It never merges on a local review and green CI alone. Review its last branch
in full and record your verdict for that exact commit in `queue/frontier-reviews.jsonl` (`reviewer`
is `claude` or `codex`). Your own work goes first, and you may block, fix or cancel Atlas's work
with the usual control files; Atlas can't touch yours.

On the Mac, check the private `../HANDOFF.md`, `../queue/STATUS.md` and active controls when
taking over. Follow the [review procedure](scripts/local-coder/README.md#review-and-rework)
and update the handoff before switching sessions.

## Review rules

- Plans, interfaces, specs, and code touching security, private or restricted data, or parsing of
  outside input get an **adversarial review** and a revision before they are queued or merged.
- Every PR must pass the `ci` check. If `main`'s CI fails, no release is made.
- Brain never shows mock data when installed. A page whose backend isn't wired shows as not
  built; a feature PR updates the page state in `src/control_center/build.py` and its test.
- Brain's look: "Still Water", Apple-style continuous, concentric corners and on-grid spacing
  (`make corners` enforces it).
- A PR that changes code, config, scripts or personas updates `docs/STATUS.md` (CI checks it).

## Conventions

- Python 3.12+, `uv`; Node 22, `pnpm` 10. `make install`, `make dev`, `make ci` (everything CI
  runs). See [docs/engineering/onboarding.md](docs/engineering/onboarding.md).
- Every file starts with a comment saying what it's for; every exported function has a docstring.
  Comments explain why. Linters cap complexity and length.
- No permission rule goes in a route or component: it belongs in the gate or the tool server.
- Outside services sit behind one adapter; persisted formats carry a version; tunables live in
  config (`config/policy.yaml`).
- Words on screen are short, plain and in sentence case.
- Branches: `claude/<topic>` for assistant work, `local/<id>` for queue output. PRs use
  `.github/pull_request_template.md`; release notes are public, so no personal details.

## This repository is public

Never commit personal details: names other than the GitHub login, family, health, finance or
rental information, addresses, account numbers, hostnames or tailnet names, or secrets. Refer to
the person as "the Owner". Personal data lives only in the vault and SQLite stores on the Mac,
never in the repo, fixtures, logs or test data (use made-up values).
