---
id: rfw1-guide-docs
kind: feature
risk: R1
priority: 64
steps: 70
minutes: 45
data_class: public
gates: [done:wg2-guide-citations]
allowed_paths:
  - src/aiplatform/jobs/guide_docs.py
  - tests/aiplatform/test_rfw1_guide_docs.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfw1_guide_docs.py
  - ruff check src/aiplatform/jobs/guide_docs.py tests/aiplatform/test_rfw1_guide_docs.py
  - ruff format --check src/aiplatform/jobs/guide_docs.py tests/aiplatform/test_rfw1_guide_docs.py
  - mypy --follow-imports=silent src/aiplatform/jobs/guide_docs.py
  - pydoclint src/aiplatform/jobs/guide_docs.py
---
# Wayfinder: load the approved documents

## Goal
Create src/aiplatform/jobs/guide_docs.py.
- `APPROVED: tuple[tuple[str, str], ...]` pairs a label with a path inside the release: ("Build spec", "docs/spec/build-spec-v2.md"), ("Pivot plan", "docs/spec/pivot-plan.md"), ("Status", "docs/STATUS.md"), ("Infrastructure", "docs/INFRASTRUCTURE.md"), ("Onboarding", "docs/engineering/onboarding.md"). These are public files of this repository. Nothing else is ever read: no folder listing and no vault.
- `MAX_DOC_BYTES = 1_000_000`.
- `load_passages(root: Path) -> list[dict[str, str]]`: for each approved file in order, open it with `O_NOFOLLOW | O_NONBLOCK`, accept only a regular file of at most MAX_DOC_BYTES in UTF-8, drop a front matter block at the top (from a first line `---` to the next `---`), and add `guide_context.passages(label, text)`. A file that is missing or refused is skipped.
- `class GuideLibrary` with `__init__(self, root: Path)` and `hits(self, query: str, k: int = 6) -> list[dict[str, str]]`. It loads once, on the first call and under a lock, and ranks with `wayfinder.search`. Before searching, take the words of `query` with `re.findall(r"[a-z0-9]+", query.lower())`, drop those under 3 letters and the common words the, and, for, how, does, what, this, that, with, are, can, where, who, why, you, and join the rest with spaces. No words left means no hits.

## Tests
Create tests/aiplatform/test_rfw1_guide_docs.py:
Use a `tmp_path` release with small made-up files, and check the real repository once.
- The passages come in APPROVED order with the right labels, and front matter is gone. A file that starts with `---` and never closes it keeps its text.
- A missing file, a symlink, a FIFO (must not hang), an over-size file and broken UTF-8 are skipped; the others load.
- An unlisted file in docs/ never appears.
- "How does the approval gate work?" ranks a passage with "approval gate" first; "how does this" gives none.
- Two threads that ask at once load the files once (count the opens).
- Every APPROVED path exists in the repository.

## Read only these
- `cat src/aiplatform/jobs/guide_context.py`
- `sed -n '/^def search/,$p' src/aiplatform/wayfinder.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
