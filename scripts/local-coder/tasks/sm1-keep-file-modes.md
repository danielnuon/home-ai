---
id: sm1-keep-file-modes
kind: fix
risk: R2
priority: 6
steps: 40
minutes: 30
data_class: public
allowed_paths:
  - scripts/local-coder/run.py
  - tests/aiplatform/test_sm1_keep_file_modes.py
  - tests/aiplatform/test_sb2c_host_git_dir.py
checks:
  - python -m pytest -q tests/aiplatform/test_sm1_keep_file_modes.py tests/aiplatform/test_sb2c_host_git_dir.py
  - ruff check scripts/local-coder/run.py tests/aiplatform/test_sm1_keep_file_modes.py tests/aiplatform/test_sb2c_host_git_dir.py
  - ruff format --check scripts/local-coder/run.py tests/aiplatform/test_sm1_keep_file_modes.py tests/aiplatform/test_sb2c_host_git_dir.py
---
# Patches: an edit never changes whether a file can be run

## Goal
An edit in the sandbox can drop a script's executable bit. Tasks ob6 and jb4 both returned
`scripts/install/install.sh` as 644 instead of 755. Git can ignore the bit when it stages: a file
that is already tracked keeps its mode, and a new file gets 644.

## Do
In `stage_all` in scripts/local-coder/run.py, put `"-c", "core.fileMode=false"` before
`"--git-dir"` in the `git(...)` call. Change the docstring's first line to
`Stage every file of ``repo`` in the kept git folder, which the clone can't change; modes stay.`
Change nothing else in that file.

## Tests
- In tests/aiplatform/test_sb2c_host_git_dir.py, change only the expected arguments of the test that
  checks the `git` call of `stage_all`, so that it expects the two new ones.
- Create tests/aiplatform/test_sm1_keep_file_modes.py. Load run.py the way test_sb2c_host_git_dir.py
  does. Skip each test when `shutil.which("git")` is None. In a real repository in `tmp_path`, set
  user.name and user.email to made-up values, commit `run.sh` with mode 755 and `note.txt` with mode
  644, call `keep_git(repo, kept)`, and then:
  - write new text to run.sh, chmod it to 644, call `stage_all(repo, kept)`:
    `git --git-dir <kept>/.git ls-files -s run.sh` starts with `100755`, and
    `git --git-dir <kept>/.git show :run.sh` is the new text;
  - chmod run.sh to 644 without changing its text: `git --git-dir <kept>/.git diff --cached --name-only`
    prints nothing;
  - chmod note.txt to 755 and change its text: it stays `100644`;
  - add a new file `new.txt`: it is staged as `100644`; delete note.txt: it is no longer listed.

## Read only these
- `grep -n "^def keep_git" -A12 scripts/local-coder/run.py`
- `cat tests/aiplatform/test_sb2c_host_git_dir.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. The sandbox has no git, so
the new tests are skipped there; the reviewer runs them. This touches a protected path: an
independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
