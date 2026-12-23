---
id: lr5c-review-diff
kind: feature
risk: R2
priority: 1
steps: 50
minutes: 35
data_class: public
allowed_paths:
  - scripts/local-coder/review_diff.py
  - scripts/local-coder/run.py
  - tests/aiplatform/test_lr5c_review_diff.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr5c_review_diff.py tests/aiplatform/test_lr5_review_model.py tests/aiplatform/test_cli_image_config.py
  - ruff check scripts/local-coder/review_diff.py scripts/local-coder/run.py tests/aiplatform/test_lr5c_review_diff.py
  - ruff format --check scripts/local-coder/review_diff.py scripts/local-coder/run.py tests/aiplatform/test_lr5c_review_diff.py
  - mypy --follow-imports=silent scripts/local-coder/review_diff.py
  - pydoclint scripts/local-coder/review_diff.py
---
# Local coder: give a review its diff as a file

## Goal
A local review must read what a branch changed, but its sandbox has no git. The host writes the diff into the task clone before the agent starts. This is protected code: an independent reviewer reads every line.

1. Create scripts/local-coder/review_diff.py. The module docstring says the paragraph above in your own words. Standard library only, plus `import review_job` (same folder). One function, `write_change(repo: Path, base: str, sha: str) -> None`, with a docstring that has `Args:` and `Raises:`:
   - `base` and `sha` must each fully match `[0-9a-f]{40}`, else `ValueError("a review needs two full commit ids")`, before any command.
   - Run once, with `subprocess.run(..., check=True, capture_output=True, timeout=60)`: `["git", "-C", str(repo), "diff", "--no-ext-diff", "--no-textconv", "--no-color", f"--output={repo.resolve() / review_job.DIFF_PATH}", base, sha]`. Git writes the file itself, so bytes that are not UTF-8 do no harm. Do not catch errors: a review without its diff must not start.
2. scripts/local-coder/run.py: add `from review_diff import write_change` to the sibling imports. In `parse_args`, after `--review-model`, add `ap.add_argument("--review-base", default="", help="the commit the reviewed change starts from")`. In `main`, right after the line `git_config = (repo / ".git" / "config").read_bytes()`, add `if args.review_model:` with `write_change(repo, args.review_base, base_sha)` inside. (`base_sha` is the reviewed commit: a review runs on the finished branch.) Change nothing else.

## Tests
Create tests/aiplatform/test_lr5c_review_diff.py. Copy the `LOCAL_CODER` and `sys.path.insert` lines of tests/aiplatform/test_factory_contracts.py, then `import review_diff` and `import review_job`. The sandbox has no git, so never run it: monkeypatch `review_diff.subprocess.run` with a fake that records its arguments.
- `write_change(tmp_path, "b" * 40, "a" * 40)`: exactly one command, equal to the whole list written out in the test, with `check` True and a `timeout`.
- "main", "a" * 39, "A" * 40, "a" * 40 + "\n" and "", each as `base` and as `sha`: ValueError, and no command ran.
- The fake raising `subprocess.CalledProcessError(128, "git")`: the error comes out.
- run.py: parse its text with `ast` (do not import it). Inside `main` there is exactly one call to `write_change`; its arguments unparse to `repo`, `args.review_base` and `base_sha`; it is the only statement of an `if` whose test unparses to `args.review_model`; and its line is before the call to `make_agent`.

## Read only these
- `grep -n '"--review-model"' -B1 -A4 scripts/local-coder/run.py`
- `sed -n '/^sys.path.insert/,/^litellm.suppress/p' scripts/local-coder/run.py`
- `sed -n '/    git(repo, "checkout"/,/^    config = /p' scripts/local-coder/run.py`
- `grep -n '^DIFF_PATH' -A4 scripts/local-coder/review_job.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`
- `sed -n '/^def test_main_passes_review_model/,/^# ---/p' tests/aiplatform/test_lr5_review_model.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
