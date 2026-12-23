---
id: rn1-no-renames
kind: fix
risk: R2
priority: 3
steps: 60
minutes: 40
data_class: public
allowed_paths:
  - scripts/local-coder/run.py
  - tests/aiplatform/test_rn1_no_renames.py
checks:
  - python -m pytest -q tests/aiplatform/test_rn1_no_renames.py
  - ruff check scripts/local-coder/run.py tests/aiplatform/test_rn1_no_renames.py
  - ruff format --check scripts/local-coder/run.py tests/aiplatform/test_rn1_no_renames.py
  - mypy --follow-imports=silent scripts/local-coder/run.py
---
# Local coder: list both sides of a rename in the patch and the touched files

## Goal
scripts/local-coder/run.py builds the task's `patch.diff` and its list of touched files with `git diff --cached` against the base. Git detects renames by default, so a moved file appears only under its new name: in `--name-only` output the old path is missing, so the `allowed_paths` check never sees that the old file was removed, and the protected-path gate (which reads `FileDiff.path`, the new path) never sees it either. Moving a protected file to an allowed name would pass both.

Fix: add a helper and use it in place of the three inline `git diff --cached` calls (patch, `--name-only`, `--numstat`) near `reset_git(repo, git_config)`:

```python
def staged_changes(repo: Path, base_sha: str) -> tuple[str, list[str], str]:
    """The staged patch, touched paths and numstat against ``base_sha``, renames split.

    Every call passes ``--no-renames`` so a moved file shows as a deletion of the old path and
    a creation of the new one, in the patch and in the touched list. Paths come from
    ``--name-only -z`` (NUL-separated), so a path with spaces stays one entry.
    """
```

- patch: `git(repo, "diff", "--cached", "--no-renames", "--binary", base_sha)`.
- touched: `git(repo, "diff", "--cached", "--no-renames", "--name-only", "-z", base_sha)` split on `"\0"`, empty entries dropped.
- numstat: `git(repo, "diff", "--cached", "--no-renames", "--numstat", base_sha)`.
Keep everything else in that block as it is (the patch is still written to `patch.diff`, `touched` still feeds the `allowed_paths` check, numstat still goes to `timeline.final`). Do not change any other function.

Create tests/aiplatform/test_rn1_no_renames.py. The sandbox has no git, so do not run it: load run.py with `importlib.util.spec_from_file_location` (as tests/aiplatform/test_local_coder_shim.py loads worker_shim; read its first 20 lines). run.py imports `litellm`, `yaml`, `minisweagent.agents.default`, `minisweagent.environments.docker` and `minisweagent.models.litellm_model`, which the sandbox and CI lack: before executing the module, put stand-ins in `sys.modules` (`types.ModuleType` objects; give the three minisweagent modules a `DefaultAgent`, `DockerEnvironment` and `LitellmModel` class each, and the parent packages `minisweagent`, `minisweagent.agents`, `minisweagent.environments`, `minisweagent.models`) with a module-scoped fixture that removes them afterwards. Insert scripts/local-coder on `sys.path` first so run.py finds `job_usage` and `timeline`, then monkeypatch `run.git` with a fake that records its arguments and returns canned text. Tests:
- `staged_changes` calls git three times and every call contains `"--no-renames"` and `"--cached"` and ends with the base sha.
- The touched list splits NUL-separated output: `"a.py\0dir/b c.py\0\0"` gives `["a.py", "dir/b c.py"]`.
- The patch and numstat strings are returned unchanged.
- Empty output gives `("", [], "")`.

## Read only these
- `sed -n 1,30p scripts/local-coder/run.py`
- `sed -n '/^def git(/,/^def reset_git(/p' scripts/local-coder/run.py`
- `sed -n 415,450p scripts/local-coder/run.py`
- `sed -n 1,20p tests/aiplatform/test_local_coder_shim.py`
- `sed -n 30,52p scripts/local-coder/run.py` (its imports)

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
