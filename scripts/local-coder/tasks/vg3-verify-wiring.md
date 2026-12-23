---
id: vg3-verify-wiring
kind: feature
risk: R2
priority: 4
steps: 100
minutes: 60
data_class: public
depends_on: [vg2-run-gates]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_vg3_verify_wiring.py
checks:
  - python -m pytest -q tests/aiplatform/test_vg3_verify_wiring.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_vg3_verify_wiring.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_vg3_verify_wiring.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: run the factory gates in `verify`

## Goal
`verify` in scripts/local-coder/task_queue.py re-runs the spec's checks in a fresh contained clone. After all checks pass, it must now call `verify_gates.run_gates` and return its result. Change only `verify`, add the two private helpers below, add `import verify_gates` next to `import spec_check`, and give gate failures retry advice in `attempt`. Do not change any other function. This file is protected: an independent reviewer reads every line of your patch.

1. In `verify`, after the checks loop passes:
   - `front = parse_front(spec_text)` (read the spec once, reuse it for `checks`).
   - `patch = (task_dir / "patch.diff").read_text()`.
   - `protected = _base_file(result["base"], "config/factory/protected_paths.txt")`; when it returns None, return `(False, "protected list missing on the base")`.
   - Copy the gate script from the base, never from the clone: `script = _base_file(result["base"], "scripts/local-coder/mutate.py")`; when None, return `(False, "mutate.py missing on the base")`; write it to `clone / verify_gates.MUTATE_SCRIPT`.
   - `ok, note = verify_gates.run_gates(front, patch, protected, runner, lambda: (clone / verify_gates.MUTATION_REPORT).read_text())` where `runner(command, on_base, timeout_s)` calls `_gate_run(run, check_dir, task["class"], result["base"], command, on_base, timeout_s, log)`.
   - Return `(ok, f"{len(checks)} checks passed" + (f"; {note}" if note else ""))` when ok, else `(False, note)`.
   - Remove the two untracked gate files from `clone` before returning (`unlink(missing_ok=True)`), so `publish` never sees them.
2. `_base_file(base: str, path: str) -> str | None`: `git -C <REPO> show <base>:<path>` with `subprocess.run(..., capture_output=True, text=True, check=False, timeout=60)`; the stdout on exit 0, else None. Read from `REPO`, the mini's own repo, never from the clone.
3. `_gate_run(run, check_dir, cls, base, command, on_base, timeout_s, log) -> tuple[int, str]`:
   - When `on_base` is false, run in `check_dir` (the clone with the whole patch).
   - When `on_base` is true, build `red_dir = check_dir.parent / f"{check_dir.name}-red"`: remove it, clone `REPO` into `red_dir / "repo"` exactly as `verify` clones (same `--no-hardlinks --no-checkout`, then `checkout -q --detach <base>`), then apply only the patch's test files: `git -C <red repo> apply --index --include=tests/* <check_dir.parent / name of patch>`. Use the same `patch.diff` path as `verify`. Run in `red_dir`. Remove `red_dir` afterwards (in `finally`).
   - Run the command like `run_contained` does (same `docker create` arguments and `run.proxy_problems` refusal), but capture the container's output: `subprocess.run(["docker", "start", "-a", cid], capture_output=True, text=True, timeout=timeout_s, check=False)`; on `subprocess.TimeoutExpired` return `(124, "")`. Append the output to `log` (local only). Always `docker rm -f` the container. A containment refusal returns `(125, "")`.
   - Never put the output in a note; only `run_gates` reads it.
   Pass the paths `_gate_run` needs as arguments (add a `patch: Path` argument after `base` if that is simpler); keep its argument count at 9 or fewer with a `# noqa: PLR0913` comment that says why.
4. In `attempt`, when `verify` fails with a note starting `"gate: "`, `"red check: "` or `"mutation: "`, raise `AttemptFailed(note, feedback=...)` with advice: for `gate: touches protected paths` say "Do not change protected files (config/factory/protected_paths.txt lists them); undo those changes."; for `gate: weakens tests` say "Do not remove or skip tests or weaken assertions; restore them."; for `red check:` say "Your new tests must fail on the base before the code exists; make them test the behaviour the spec asks for."; for `mutation:` say "Your tests do not catch enough changes to the code you wrote; add assertions on exact values and edge cases." Other failures keep raising `AttemptFailed(note)` as today.

Create tests/aiplatform/test_vg3_verify_wiring.py. Import the module as tests/aiplatform/test_local_queue.py does (read its first 40 lines). Do not run Docker or git: monkeypatch `task_queue.sh`, `task_queue.run_contained`, `task_queue._base_file`, `task_queue._gate_run` and `verify_gates.run_gates` as needed, and use `tmp_path` for `task_dir` with a `spec.md`, a `patch.diff` and a `-check/repo` folder. Fake the `run` module with `monkeypatch.setitem(sys.modules, "run", fake)` where `fake` is a `types.SimpleNamespace`. Tests:
- All checks pass and `run_gates` returns `(True, "mutation: score 0.9")`: `verify` returns `(True, "2 checks passed; mutation: score 0.9")`; with note `""` it returns `(True, "2 checks passed")`.
- `run_gates` returns `(False, "gate: touches protected paths: x")`: `verify` returns exactly that.
- A failing check returns before `run_gates` is called (assert it was not called).
- `_base_file` returning None for the protected list gives `(False, "protected list missing on the base")` and `run_gates` is not called.
- `run_gates` receives the spec's front matter, the patch text and the protected text, and `read_report` reads `clone / MUTATION_REPORT`.
- The mutate script written into the clone has the base's text (from `_base_file`), and both gate files are gone from the clone after `verify` returns, pass or fail.
- `attempt`'s advice: with `verify` monkeypatched to return `(False, "mutation: score 0.5 under 0.8")`, the raised `AttemptFailed` has a non-empty `feedback` mentioning "assertions"; with `(False, "check failed: x")` its feedback is empty. Build the other inputs `attempt` needs the way test_local_queue.py builds them, or call a small private helper `_gate_feedback(note) -> str` that you add and test directly (then `attempt` uses it).

## Read only these
- `sed -n 54,80p scripts/local-coder/task_queue.py`
- `sed -n '/^def verify(/,/^def publish(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def attempt(/,/^def execute(/p' scripts/local-coder/task_queue.py`
- `sed -n 1,90p scripts/local-coder/verify_gates.py` (only the constants and `Runner`)
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
