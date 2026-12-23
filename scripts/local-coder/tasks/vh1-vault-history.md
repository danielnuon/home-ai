---
id: vh1-vault-history
kind: feature
risk: R2
priority: 8
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/aivault/history.py
  - tests/aiplatform/test_vh1_vault_history.py
checks:
  - python -m pytest -q tests/aiplatform/test_vh1_vault_history.py
  - ruff check src/aiplatform/aivault/history.py tests/aiplatform/test_vh1_vault_history.py
  - ruff format --check src/aiplatform/aivault/history.py tests/aiplatform/test_vh1_vault_history.py
  - mypy --follow-imports=silent src/aiplatform/aivault/history.py
  - pydoclint src/aiplatform/aivault/history.py
---
# Vault: keep a local history of the notes

## Goal
Spec v2 7.1 keeps the vault in a local git repository that is never pushed; nothing makes one yet. Create the new file src/aiplatform/aivault/history.py. The vault service (user aivault) will call it; another task connects it.

The repository's own folder is `<root>/_system/history.git`, not `.git` in the vault: it holds the text of restricted notes, and only aivault can open `_system`. The module docstring says that, that only Markdown notes are kept, that a note deleted from the vault stays in the history, and that nothing is ever pushed.

Constants with docstrings: `GIT = "/usr/bin/git"`, `TIMEOUT_S = 120.0`, `EXCLUDE = ("*", "!*/", "!*.md", ".*", "/_system/", "/inbox-untrusted/")` (the order matters: only `.md` files, no hidden names, no system or inbox files).

`class HistoryError(RuntimeError)`: git failed; the message names the step and the exit status, never git's output, which can hold a note's path.

`type Run = Callable[[list[str], dict[str, str], Path], int]`: the arguments, the environment and the working folder; returns the exit status.

1. `run_git(args, env, cwd) -> int`: `subprocess.run([GIT, *args], env=env, cwd=cwd, stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL, timeout=TIMEOUT_S, check=False).returncode`. `OSError` or `subprocess.TimeoutExpired` becomes `HistoryError("git did not run")` raised `from None`.
2. `snapshot(root: Path, now: datetime, run: Run = run_git) -> bool`: one commit of the notes as they are; True when something changed. Every call gets exactly this environment and `cwd=root`: `PATH=/usr/bin:/bin`, `HOME=/var/empty`, `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_DIR=<root>/_system/history.git`, `GIT_WORK_TREE=<root>`. Steps:
   - `GIT_DIR` a symlink: `HistoryError("history folder is a link")`, before any git call.
   - No `HEAD` file in `GIT_DIR`: `["init", "--quiet"]`; not 0 raises `HistoryError`. Then set `GIT_DIR` to mode 0o700.
   - Always write `GIT_DIR/info/exclude` again from `EXCLUDE`, one per line (make `info` if it is missing), and remove a left-over `GIT_DIR/index.lock`: this process is the only user, so a lock means an earlier run died.
   - `["add", "--all", "--ignore-errors", "--", "."]`: 0 and 1 are fine (1: a file could not be read; the rest is kept), anything else raises.
   - `["diff", "--cached", "--quiet"]`: 0 returns False, 1 goes on, anything else raises.
   - `["-c", "user.name=vault", "-c", "user.email=vault@localhost", "-c", "core.hooksPath=/dev/null", "commit", "--quiet", "--no-verify", "--no-gpg-sign", "-m", f"Notes at {now:%Y-%m-%d %H:%M}"]`: not 0 raises. Return True.

## Tests
Create tests/aiplatform/test_vh1_vault_history.py.
With a fake `run` that records its calls, returns chosen statuses and, for `init`, makes `GIT_DIR` with an empty `HEAD`:
- A first run makes the four calls in order, with exactly those arguments, that environment and that folder; `info/exclude` holds the six lines; the folder has mode 0o700.
- A second run has no `init`; `diff` returning 0 gives False and no commit.
- An `index.lock` is gone when `add` is called. A changed `info/exclude` is written again.
- `add` returning 1 still commits; 128 raises. `init`, `diff` with 128 and `commit` with 1 raise. The message holds the status and not the vault's path.
- `history.git` as a symlink raises and `run` is never called.
- `run_git` with `GIT` patched to a path that does not exist raises `HistoryError` with no `__cause__`.
With real git, marked `@pytest.mark.skipif(not Path(history.GIT).exists(), reason="git is not installed")`:
- A vault with a note in `public/notes`, `internal/notes` and `restricted/notes`, a `.pdf`, a hidden `.md`, `_system/x.md` and `inbox-untrusted/mail.md`: `git ls-files` names exactly the three notes. A second snapshot gives False; after deleting one note, True. A hook file `hooks/pre-commit` that writes a marker never runs.

## Read only these
- `sed -n 1,60p src/aiplatform/vault/layout.py`

## Boundaries
Only the listed paths. Never edit a test_*contracts.py file, or a docstring or constant it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or a search query, in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
All checks pass.
