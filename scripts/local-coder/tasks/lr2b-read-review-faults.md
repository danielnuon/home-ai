---
id: lr2b-read-review-faults
kind: feature
risk: R1
priority: 4
steps: 70
minutes: 40
data_class: public
depends_on: [lr1b-candidate-faults]
allowed_paths:
  - scripts/local-coder/local_review.py
  - tests/aiplatform/test_lr2_read_review.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr1_candidates.py tests/aiplatform/test_lr2_read_review.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/local_review.py tests/aiplatform/test_lr2_read_review.py
  - ruff format --check scripts/local-coder/local_review.py tests/aiplatform/test_lr2_read_review.py
  - mypy --follow-imports=silent scripts/local-coder/local_review.py
---
# Local reviewer: refuse every bad verdict file, and never raise

## Goal
In scripts/local-coder/local_review.py the docstrings of `verdict_text` and `read_review` are right and the bodies are not. The patch is outside input. Fix the code, not the docstrings.

1. `verdict_text`: the header search only matches plain files. So a link is reported as a missing file, and a patch that has the verdict twice, once plain and once as a link, is accepted. Do it in this order:
   - `headers = re.findall(rf"^diff --git a/{path} b/{path}\n(.*)$", patch, re.MULTILINE)` with `path = re.escape(review_job.VERDICT_PATH)`. Unless there is exactly one, raise `ValueError("the review wrote no verdict file")`.
   - When that next line does not start with "new file mode ", raise the same error. When it is not exactly `new file mode 100644` or `new file mode 100755`, raise `ValueError("the verdict is not a plain file")`.
   - `files` is every object of `diffcheck.parse_diff(patch)` whose `path` is the verdict path. Unless there is exactly one, it is `created` and it has `added` lines, raise the first error.
2. `read_review`: a verdict of 50,000 "[" makes the JSON parser raise `RecursionError`, which would stop the caller. Run `verdict_text` and `verdict.parse_verdict` in one `try` and catch `(ValueError, RecursionError)`. For `RecursionError` the error text is "the verdict is nested too deeply".
3. `read_review`: remove the lines that turn an approval with blocking findings into "none". `parse_verdict` already refuses that. Build the record in one place, so the ten keys are written once: start from the "none" record and change `verdict`, `blocks`, `findings` and `probes` when the parse worked.

## Tests
Change only tests/aiplatform/test_lr2_read_review.py. Each new case must fail without its fix. Keep every existing case.
- Exact `error` texts: "the review wrote no verdict file" for an empty patch, another path, a changed (not new) file, the same file twice, and a file without lines; "the verdict is not a plain file" for modes 120000 and 160000.
- `test_modifies_existing` builds a patch with a "new file mode" line, which a changed file never has. Use `index 1111111..2222222 100644` as the line after the header.
- An approving plain verdict followed by the same path with mode 120000, and the two in the other order: verdict "none", the first error text.
- A verdict file whose json block is 50,000 times "[": verdict "none", `error` "the verdict is nested too deeply", and nothing is raised.
- An approval with a blocking finding: verdict "none", `blocks` None, `findings` [], and a non-empty `error`.
- Mode 100755 is read like 100644.
- `test_error_cut_to_200`: use the `monkeypatch` fixture instead of assigning and restoring by hand.

## Read only these
- `sed -n '/^def verdict_text/,/^def frontier_records/p' scripts/local-coder/local_review.py`
- `cat tests/aiplatform/test_lr2_read_review.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
