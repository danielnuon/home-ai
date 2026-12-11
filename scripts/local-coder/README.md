# Local coding agent (decision 226)

Claude threads hand scoped build work to the mini's local model to save Claude usage. Claude
writes the task spec and reviews the patch; the local model does the typing. Nothing the local
agent produces reaches a branch or a pull request until a Claude thread has reviewed it, and
nothing merges without the Owner.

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

Tests, docs, boilerplate and small fixes with a clear done-when: one to three files, checks
that run offline. Keep design, the security-critical components themselves (spec 1.2 rule 5), multi-module changes
and anything ambiguous on Claude. The 35B model is a general model, weaker than Claude on hard
multi-step work.

## One-time setup (as `owner`, no sudo)

```bash
cd ~/home-ai/local-coder
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python mini-swe-agent==2.4.6
# The sandbox image, built offline from Linux wheels of the repo's dependencies:
~/hw/bin/python -m pip download -r <repo>/scripts/local-coder/image/requirements-linux.txt \
  --dest image/wheels --only-binary=:all: --python-version 3.12 --implementation cp \
  --platform manylinux_2_28_aarch64 --platform manylinux2014_aarch64 --platform manylinux_2_17_aarch64
cp <repo>/scripts/local-coder/image/Dockerfile image/
docker build --network none -t aip-coder:py312 image
```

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
  A failure that would repeat on retry blocks at once: a prompt that outgrew the CODE context
  (split the spec with `replaces`) or front matter YAML can't read (fix the spec).
- Tell the queue what review decided with an empty `~/home-ai/queue/control/<id>.<verb>` file:
  `done` (merged), `retry`, `block` or `cancel`. A new spec with the same id replaces an idle one.
- `~/home-ai/queue/STATUS.md` lists what needs Claude (branches to review, blocked tasks) and
  every task; `status.json`, `events.jsonl` and `logs/` hold the rest.

The LaunchAgent runs the supervisor from `~/home-ai/wt-queue`, a detached worktree it moves to
`origin/main` before each start, so merged queue changes reach the mini on their own.

## Reviewing (the Claude thread's job)

1. `exit_status` is `Submitted` and `outside_allowed_paths` is empty. Otherwise discard.
2. Read `patch.diff` in full, as you would a stranger's pull request: correctness, tests that
   really test, no weakened assertions, no surprise files, repo style (spec 17.18).
3. Apply it in your own worktree (`git apply`), run the spec's checks and `make lint` there.
4. Fix small problems yourself, or re-run with a sharper spec. Two failed runs: do it on Claude.
5. Commit, push and open the PR as usual, saying in its body that the local agent wrote it.
   Ask the Owner before merging.

## Limits of this first version

- It runs as `owner`, who can reach Colima's Docker socket directly, so containment is checked
  by `run.py` rather than enforced by the Docker API proxy (which admits only `aitools`). The
  platform's own D4 implementation step (spec 17) should run it through the tool server.
- Runs are recorded in `runs.jsonl`, not yet in the audit log.
- The mlx-lm server here is the stock one, separate from the platform's MLX worker (decision
  224, `127.0.0.1:8402`); it is stopped after each run it started. While that worker is up with
  the resident model, `run.py` refuses to start a second copy (about 25GB). The next step is to
  call the worker itself through a small OpenAI-compatible shim, so both share one copy.
