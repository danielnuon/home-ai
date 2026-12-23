---
id: rp9-plan-docstring
kind: fix
risk: R1
priority: 12
steps: 25
minutes: 20
data_class: public
depends_on: [rp8-exact-hex]
allowed_paths:
  - scripts/local-coder/replay_cases.py
  - tests/aiplatform/test_rp9_blank_ids.py
checks:
  - python -m pytest -q tests/aiplatform/test_rp9_blank_ids.py tests/aiplatform/test_rp8_exact_hex.py
  - ruff check scripts/local-coder/replay_cases.py tests/aiplatform/test_rp9_blank_ids.py
  - ruff format --check scripts/local-coder/replay_cases.py tests/aiplatform/test_rp9_blank_ids.py
---
# Put back the docstring of paired_runs

## Goal
rp8 fixed the commit id check but also replaced the docstring of `paired_runs` in
scripts/local-coder/replay_cases.py. The new one says the function runs engines. It runs nothing: it
only lists the runs to make. The rules for its input are gone too.

## Read only these
- `sed -n '/^def _validate_case/,$p' scripts/local-coder/replay_cases.py`
- `sed -n 1,30p tests/aiplatform/test_rp8_exact_hex.py` (how to load the module and build cases)

## Do
1. Replace the docstring of `paired_runs` with exactly this text:
```
    """Build paired engine runs from approved build-replay cases.

    Args:
        cases: Ten unique nonblank task_id, full lowercase 40-hex base_sha,
            full lowercase 40-hex reference_sha (different from base_sha),
            and 64-hex spec_digest tuples.
        reverse_first: When True, *opencode* runs before *mini-swe-agent*
            for every case.  Defaults to False.

    Returns:
        Ten flat (task_id, engine, base_sha, digest) entries derived from
        the first five cases, two consecutive engines per item.

    Raises:
        ValueError: If *cases* is not exactly ten items, contains duplicate
            task ids, blank task ids, malformed hex values, identical base
            and reference shas, or *reverse_first* is not a bool.
    """
```
2. Create tests/aiplatform/test_rp9_blank_ids.py: from ten good cases, one whose task id is "", one
   whose task id is "  " and one that repeats the id of the first case each raise ValueError.

## Do not
Change any code in replay_cases.py, only that docstring. Do not change any other file.

## Done when
Every check passes in /work.
