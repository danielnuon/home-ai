---
id: d1-release-version-tests
kind: tests
allowed_paths:
  - tests/aiplatform/test_release_version.py
checks:
  - python -m pytest -q tests/aiplatform/test_release_version.py
  - ruff check tests/aiplatform/test_release_version.py
  - ruff format --check tests/aiplatform/test_release_version.py
---
# Test release versions and release notes

## Goal
`src/aiplatform/release/version.py` gives Brain updates calendar versions (`v2026.12.3`) and
builds each release's notes from merged pull requests (decision 228). It is implemented; write
its tests. Do not change the module.

## How to work
- Read only `src/aiplatform/release/version.py`. Do not read other files.
- Write the tests in two parts (versions, then notes), running pytest after each. Keep each
  test short; about 12 tests in all.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
Create `tests/aiplatform/test_release_version.py` (one-line module docstring naming decision
228, plain functions with `-> None` and one-line docstrings). Import with
`from aiplatform.release import version` and `from datetime import date`.

Versions, cover:
- `parse`: `"v2026.12.3"` gives `(2026, 12, 3)`; each of these gives None: `"2026.12.3"`,
  `"v2026.13.1"`, `"v2026.0.1"`, `"v2026.01.1"`, `"v2026.12.0"`, `"v2026.12.03"`,
  `"v2026.12.3-rc1"` (use `pytest.mark.parametrize`).
- `newest`: compares by number, so `["v2026.12.9", "v2026.12.10"]` gives `"v2026.12.10"`;
  ignores non-release tags; `[]` and `["latest"]` give None.
- `next_version`: no tags gives `v2026.12.1` for `date(2026, 12, 5)`; continues the month
  (`["v2026.12.9", "v2026.12.10"]` gives `v2026.12.11`); a new month restarts at 1
  (`["v2026.11.4"]` on `date(2026, 12, 1)` gives `v2026.12.1`); a new year (`["v2026.12.7"]` on
  `date(2027, 1, 2)` gives `v2027.1.1`); a newest tag from a later month than today continues
  that month, never going back (`["v2027.1.1"]` on `date(2026, 12, 31)` gives `v2027.1.2`).
- Oracle property: for 200 random cases (use `random.Random(0)`), build a list of 0 to 5 random
  valid tags and a random date in 2026 to 2027; the result of `next_version` parses, and is
  strictly newer than every tag in the list (compare `parse` tuples).
- `display`: `"v2026.12.3"` gives `"2026.12.3"`; `"abc"` is returned unchanged.
- `pr_numbers`: subjects are newest first and the result is oldest first, without repeats:
  `["Merge pull request #12 from a/b", "Fix x (#11)", "Direct commit", "Again (#11)"]` gives
  `[11, 12]`.

Notes, cover (each PR is a dict with `number`, `title`, `body`, `labels`):
- `note_of`: a body line `**Release note:** Shows versions` gives `"Shows versions"`;
  `Release note: <!-- one line -->` falls back to the title; no body falls back to the title.
- `labels_of`: accepts both `["fix"]` and `[{"name": "fix"}]`.
- `release_notes`: a `feature` and a `fix` PR give `### New` before `### Fixes`, each line
  ending ` (#N)`; a PR labelled both `feature` and `fix` appears once, under New; a `migration`
  label puts `**Includes a database change.**` on the first line; an `internal` PR is left out;
  only internal PRs give the "Behind-the-scenes" line; the result always ends with one `\n`.

## Do not
Change any other file. No third-party imports beyond pytest.

## Done when
Every command under `checks` passes.
