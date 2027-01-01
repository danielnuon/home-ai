# Local coding agent (decision 226)

Codex and Claude plan, return findings and independently review the work. The mini writes
ordinary patches and their corrections in isolated jobs. A `local/*` branch is a review
candidate. Merging requires the Owner's authorization and successful independent checks.

- **Agent:** [mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent) 2.4.6, a bash-only
  agent of about 2,000 lines, run as a library from `run.py`. Chosen over OpenCode, Aider and
  Qwen Code for its small surface (no server, no web UI, no plugin or upgrade endpoint, no repo
  config it auto-loads); see decision 226 for the search behind it.
- **Model:** the resident `mlx-community/Qwen3.6-35B-A3B-OptiQ-4bit` on the stock `mlx_lm.server`
  at `127.0.0.1:8420` (decision 220, CDR-0002). Not Qwen3-Coder-30B: it followed 2 of 3
  injected instructions in the Phase 0a probe.
- **Containment:** every command runs in a container from `aip-coder:py312` with no network, a
  read-only root, all capabilities dropped, a numeric non-root user, the `test` (or `build`)
  class limits, the development lane's cgroup and only the task's clone mounted. `run.py`
  checks the running container with the Docker API proxy's own `check_create` and stops on any
  problem. The model server listens on loopback only; the container cannot reach it.

## What it is for

Give the mini one function, a small component or about ten tests per task, with one to
three allowed files and offline checks. Split larger changes at reviewed interfaces.
Keep security-sensitive code and decisions with a frontier session (Codex or Claude, whichever
claimed it) as described in [AGENTS.md](../../AGENTS.md).

## One-time setup (as `owner`, no sudo)

```bash
cd ~/home-ai/local-coder
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python mini-swe-agent==2.4.6
# The sandbox image, built offline from Linux wheels of the repo's dependencies:
~/hw/bin/python -m pip download -r <repo>/scripts/local-coder/image/requirements-linux.txt \
  --dest image/wheels --only-binary=:all: --python-version 3.12 --implementation cp \
  --platform manylinux_2_28_aarch64 --platform manylinux2014_aarch64 --platform manylinux_2_17_aarch64
cp <repo>/scripts/local-coder/image/Dockerfile <repo>/scripts/local-coder/image/web-check image/
# Node and the front end's packages for Linux; needs node on the machine that runs it:
sh <repo>/scripts/local-coder/image/prepare_web.sh <repo> image
python3 <repo>/scripts/local-coder/image/write_cli_config.py image/cli-config.json
docker build --network none -t aip-coder:py312 image
```

**Front-end tasks.** In the sandbox, `web-check` checks Brain's front end offline. Under a spec's
`checks`, name `web-check types`, `web-check lint FILE...`, `web-check test FILE...` (test files) and,
after an API change, `web-check schema`. `web-check all` takes two to three minutes. Two commands
repair files and belong in the task's text, never under `checks`: `web-check write-schema` and
`web-check write-format FILE...`. A reviewer still looks for `it.skip`, which passes here and in ci,
and for unused exports, which only ci finds.

An ad hoc Docker `-v` bind from the Mac home can create empty directories at the same path in
Colima. The Phase 3 containment check will fail even if the home is not mounted. Prefer the
queue's `web-check`. For manual checks use an existing scratch directory under `work/local-coder`
in the configured data root and `--mount` with an existing source. Never mount a home folder.

When `pnpm-lock.yaml` changes on main, the image's packages are out of date: every `web-check` stops
with exit 3 until `prepare_web.sh` and `docker build` have run again. Rebuild while no task is
running, because the queue checks a finished task in a new container. A branch from before the
change needs main merged into it.

The model weights are already in `~/hf` from Phase 0a; `~/hw` is the Phase 0a venv with mlx-lm.

## Running a task

1. Write a spec from `TASK_TEMPLATE.md` (see `examples/canonical-tests.md`).
2. Run it against a ref of the repository:

   ```bash
   ~/home-ai/local-coder/.venv/bin/python scripts/local-coder/run.py \
     --repo ~/home-ai/repo --base origin/main --spec task.md
   ```

   It starts the model server if it is not up (and stops it afterwards), clones the repo into
   `work/local-coder/<run>/repo`, runs the agent and prints `result.json`. The run folder holds
   `spec.md`, `trajectory.json`, `patch.diff` and `result.json`; `work/local-coder/runs.jsonl`
   keeps one line per run.

## The task queue (decision 230): runs without a Claude thread

`task_queue.py` keeps work moving when no Claude thread is around. A Claude thread drops specs
into `~/home-ai/queue/inbox/`; the `com.aiplatform.local-queue` LaunchAgent wakes on the drop
(and every 15 minutes), runs each eligible spec through `run.py`, re-runs the spec's `checks`
itself in a fresh sandbox clone built from the mini's repo, and pushes a passing patch as branch
`local/<id>`. It never opens a pull request or merges. It exits when idle.

- Install or refresh, as the Owner: `scripts/local-coder/install-queue.sh`.
- Queue fields in a spec's front matter: `depends_on: [ids]` (runs once those are in review or
  done, based on the one still in review), `priority` (lower first, default 50),
  `max_attempts` (default 2), `steps`, `minutes`, `class`, and `replaces: [ids]` for a split or
  rewritten spec: each replaced task (not running, not merged) becomes `superseded`, linked to its
  replacements, and anything that depended on it waits for those instead. For a split queued
  before `replaces` existed, write the replacement ids into `control/<old-id>.split`.
- A failed attempt is retried until `max_attempts`, then `blocked`. A failure outside the task
  (git, Docker, model server) does not count as an attempt; it backs off 15 minutes, and three
  such failures block the task. A task interrupted three times by restarts is blocked too.
  A retry of the same spec is told which check failed and how its output ended, and finds the
  failed attempt's files in `/tmp/previous` when it starts from the same commit (`lead.py`).
  A failure that would repeat on retry blocks at once: a prompt that outgrew the CODE context
  (split the spec with `replaces`) or front matter YAML can't read (fix the spec).
- Every coding run gets the helpers in `coach.py`: `sh /tmp/checks.sh` (tidy, then every check), a
  note at the third same error, and a warning near the limit. Over 856 runs to 2026-12-30 they
  took 14% fewer steps, and passed as often (86% against 82%, which can be chance). Every run also
  finds the files it may change, as they were, in `/tmp/original` (`lead.py`), and a large spec
  (`spec_size.py`) starts with 1.5 times its steps and minutes.
- Two coins are thrown per coding run, and `metrics.jsonl` keeps both: `quick` (thinking stops at
  3,000 tokens instead of 6,000; null when no shim set it) and `ruled` (the prompt holds the
  quality rules). Compare the halves of each over at least 200 runs a side, with their steps and
  minutes, then keep each for every run or remove it. Count only `job` `code` and first attempts:
  a retry depends on how the first one went.
- Tell the queue what review decided with an empty `~/home-ai/queue/control/<id>.<verb>` file:
  `done` (merged), `retry`, `block` or `cancel`. A new spec with the same id replaces an idle one.
- To send a finished branch back, write the review's findings into `control/<id>.fix`, one per line
  (`file:line: why`). The queue writes the fix task `<id>-f<n>` from the original spec and bases it
  on that branch. Only a task in review can be sent back; anything else is refused in the log.
- `~/home-ai/queue/STATUS.md` lists what needs Claude (branches to review, blocked tasks) and
  every task; `status.json`, `events.jsonl` and `logs/` hold the rest.

The LaunchAgent runs the supervisor from `~/home-ai/wt-queue`, a detached worktree it moves to
`origin/main` before each start, so merged queue changes reach the mini on their own.

## Review and rework

1. Refresh `origin/main` and the relevant `local/*` refs. Check the live queue and the private
   handoff beside the checkout for an existing correction before submitting another.
   Confirm `exit_status` is `Submitted`, `outside_allowed_paths` is empty and the logged
   patch matches the branch. Read the entire diff, including tests.
2. Reproduce the issue in an isolated worktree. Record a short finding with the path,
   failing input, expected result and exact offline check. Keep private data, tokens,
   full logs and transcripts out of the spec.
3. **Send the fix back to the mini.** Use a new id and `depends_on: [original-id]` to
   extend a branch in review. Chain further fixes to the latest correction. Include
   a regression case. Keep small corrections and test gaps in this loop too. When a
   task exceeds the local limits, split it into smaller specs. Use `replaces` for
   failed work only after checking dependents. A literal `done:<id>` gate still needs
   that exact id. Leave the original review open until its corrected stack lands.
4. Verify the returned patch and rerun the spec checks, lint, both full Python suites
   and mutation checks for changed logic. A test written against a stub must fail for
   the intended reason and then pass with the implementation. Send new findings through
   the same queue. Keep security-sensitive implementation with a frontier session and use synthetic
   fixtures for local tests of those boundaries.
5. Credit local work in the PR. Confirm Owner authorization and green GitHub `ci` on
   the reviewed head. After merging, verify the resulting tree on `origin/main` and
   its CI. Close the included original and rework ids together through queue controls.
6. Before handing off, record the base and reviewed commits, PR, original and rework
   ids, open findings, checks and gates in the private `HANDOFF.md`. Keep shared
   project status in `docs/STATUS.md`. The next reviewer should be able to continue
   without reading the preceding chat.

## Advisory local review

A second local model reviews finished branches beside the frontier review, so its catches and
misses can be counted before anyone relies on it. The contract is `local_review.py`.

- While a reviewer model is loaded, the queue adds `rv-<id>` tasks for public code branches: those
  in review, and closed ones that already have a frontier verdict. At most two are open at once.
- The review runs in the same no-network sandbox on the reviewed commit. The sandbox has no git, so
  `run.py` writes the change to `.git/change.diff` first (queue task lr5c). Its verdict is read from
  the patch, stored on the reviewed task as `local_review`, and never pushed. It approves, blocks
  and changes nothing. `review`, the field the integrator reads, is never written.
- Frontier verdicts go in `queue/frontier-reviews.jsonl`, one JSON object per line: `id`,
  `verdict` (`as_is`, `fix` or `rejected`), `reviewer`, `time`, `sha`, `defect` and `confirmed`.
  Write yours before you read the local one. Then add the line again with `confirmed`: true when a
  blocking local finding names a real defect, false when none does.
- `local_review.py --root ~/home-ai/queue` prints the report: defects caught, false alarms and one
  row per task. The last valid line for an id counts.

The reviewer is the 27B, which does not fit in memory beside the 35B coder. The nightly review
window below swaps them. Branches with a known defect and branches the frontier review took as is
take turns, so both missed defects and false alarms are counted. A work item's last branch goes
before all of them, because the factory can't merge it without its review.
The advisory reviews are read-only: they never write `review` or approve a branch. Only the
Owner activates the later gates that write review approval or trigger integrator merges.

### The nightly review window

The contract is `review_window.py`.

- **When:** from 01:00 for at most four hours, once a night, and only when a branch waits for a
  review. `config/factory/review_window.json` sets the hours and turns it off. No coding runs
  meanwhile. The model selector's 02:15 slot overlaps, so move one of them before that job is
  switched on.
- **How:** the queue lets its running tasks finish, asks the worker for the window, runs reviews
  and asks it to swap back. Restarting on merged queue code uses the same phases.
- **The request:** `POST /v1/mode` on the worker's existing loopback port, with the token the
  queue already holds. It can open the review window or close it, nothing else. The coding
  sandbox reaches only the shim, which does not pass it on. The worker refuses while a call runs,
  and closes the window by itself at the deadline, so a crashed queue cannot leave it open.
- **Brain chat:** a message from the Owner ends the window. The review stops, the normal model
  loads again and answers, so the first reply is slower. A long prompt being read cannot be
  interrupted; after two minutes the small fallback model answers instead. The stopped review
  runs again another night.
- **Going live:** the Owner approves one update in Brain with a passkey. The installer restarts
  the worker on the new code; the queue picks up its own part from `main`. Then check that the
  first night's window opened, that chat answers during one, and how long a swap takes, which is
  not measured yet.

### Known bugs: a catch rate with a known answer

The frontier comparison shows how the reviewer does on real work. `seeded_review.py` measures it on
bugs we already know. Queue tasks se1 to se6 build it, after lr7.

- **What it reviews:** three of the past bugs in `docs/quality/seeded-defects/` a day, in rotation,
  put back into today's code. They run only when the review window opens for other work.
- **Hidden answers:** the reviewed commits hold neither that folder nor the tests that catch the bug,
  and nothing in the task says a bug was planted. The change adds the whole file, so the diff does
  not point at the broken lines. The task's clone still holds the queue repository's older commits,
  but its sandbox has no git to read them with.
- **What counts:** a blocking finding in the right file within three lines of the bug. Anything else
  is a miss, except a run that failed for a reason outside the reviewer, which is no result.
- **Where it goes:** `queue/seeded-reviews.jsonl`, apart from the frontier comparison.
  `seeded_review.py --root ~/home-ai/queue` prints the rate per model and per bug. It says nothing
  about false alarms, because every change holds a bug.
- **Later:** the integrator's brake needs these results in its ledger (`brake_results` gives them in
  the form it takes). Until then its list stays empty and the brake stays on.
- **A new bug:** add a folder with `bug.md`, `defect.diff` and `meta.json`. List every other test file
  that fails on it in `also_caught_by`.

## Work items: from a request to one branch

The factory's planning steps (spec v2 §9.3.1, steps 1 to 6 and 8). The contract is `work_plan.py`
(what the planner may write and what becomes of it) and `work_items.py` (the folder of each item).
The queue's supervisor takes every item one step further between tasks (`step_items`).

1. The Owner's request arrives as `queue/work/<id>/request.md`. A planner task (`<id>-req`) turns it
   into requirements. It counts as internal: its text is never pushed.
2. The Owner reads `requirements.md` in Brain and approves that exact text (by its sha256). From
   then on the text is public. The planner step after it never sees the request.
3. A second planner task (`<id>-plan`) writes up to four slices as JSON: files, interface, steps,
   test cases. The parser refuses anything else and sends the reason back, three tries in all.
4. The queue writes the specs from fixed templates: per code slice an interface task, a tests task
   that must fail first, and a code task that can't touch the tests; then a note in `docs/changes/`.
   The planner can't choose checks, ids or order, or name a protected file.
5. Each task builds on the one before, so the last branch holds the whole item. Only that branch is
   reviewed and merged. Findings, or a failed CI job named in `ci.json`, become a fix task on top of
   it, at most twice; then the item parks.

Limits today: Python under `src/`, tests and docs only, no web pages. A task that fails for good
parks its item instead of being split. A local review decides only while the Owner's
`queue/reviews.enabled` file exists.

## Limits of this first version

- It runs as `owner`, who can reach Colima's Docker socket directly, so containment is checked
  by `run.py` rather than enforced by the Docker API proxy (which admits only `aitools`). The
  platform's own D4 implementation step (spec 17) should run it through the tool server.
- Runs are recorded in `runs.jsonl`, not yet in the audit log.
- The mlx-lm server here is the stock one, separate from the platform's MLX worker (decision
  224, `127.0.0.1:8402`); it is stopped after each run it started. While that worker is up with
  the resident model, `run.py` refuses to start a second copy (about 25GB). The next step is to
  call the worker itself through a small OpenAI-compatible shim, so both share one copy.
