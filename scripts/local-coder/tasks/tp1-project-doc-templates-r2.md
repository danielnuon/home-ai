---
id: tp1-project-doc-templates-r2
kind: docs
priority: 67
depends_on: [ds3-adr-numbering-r2]
allowed_paths:
  - templates/project/docs/templates
  - tests/aiplatform/test_project_doc_templates.py
checks:
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py tests/aiplatform/test_development_guards.py
  - python -m pytest -q tests/aiplatform/test_project_doc_templates.py
  - ruff check tests/aiplatform/test_project_doc_templates.py
  - ruff format --check tests/aiplatform/test_project_doc_templates.py
---
# Write the project template's document templates

## Goal
Write the document templates every product repository starts from (spec 19.2, 19.7, 22.9) under `templates/project/docs/templates/`, one Markdown file per type in `TEMPLATE_SECTIONS` of `src/aiplatform/development/docs_checks.py`: `adr.md`, `design.md`, `prd.md`, `runbook.md`, `postmortem.md`, `release-packet.md`. Then test that each passes the docs checks. Tests go in a new file `tests/aiplatform/test_project_doc_templates.py`. Phase 11, decision 235.

## Read
In `src/aiplatform/development/docs_checks.py`: `REQUIRED_KEYS`, `DOC_TYPES`, `TEMPLATE_SECTIONS`, and the signatures of `split_frontmatter`, `frontmatter_problems`, `missing_sections`.

## Do
Each template: frontmatter with every `REQUIRED_KEYS` key (id `ADR-0000` for the ADR, `TEMPLATE` for the rest; `status: draft`; `owner_role` from 19.3: ADR and design `ARC-1`, PRD `PRD-1`, runbook `REL-1`, postmortem `GOV-4`, release-packet `REL-1`; `approver: owner`; dates `2026-01-01`; `review_cadence_days: 180`; `data_class: internal`; `covers: []`; `supersedes: []`), then a `# <Type> title` line, then one `## <Section>` per template section in order, each followed by one line `_What goes here:_` and a one-sentence instruction drawn from the section name. No other content.
Test (about 4): for each file, `split_frontmatter` is not None, `frontmatter_problems` is `[]` (path = the file path), `missing_sections` is `[]` for its `type`, and every `## ` heading is in the template list (no extras). Find the files with `Path("templates/project/docs/templates")`.

## Edge cases (must be tested)
The ADR template id `ADR-0000` must match `ADR_ID`; `type: release-packet` with a hyphen.

## Rules
- **Write function bodies only.** Do not edit, reformat or remove any docstring, constant, dataclass, import of another module, or function you were not asked to write. `tests/aiplatform/test_phase11_interfaces.py` pins them and fails if you do. An earlier run of this task rewrote the module and was rejected.
- If the stub's docstring seems wrong, stop and say so in your final message instead of changing it.
- Read only what "Read" lists; use `grep -n "def \|^class\|^[A-Z_]* = \|^[A-Z_]*:" <file>` and `sed -n` for ranges. Do not read other modules.
- Implement exactly what the docstring says; do not change any signature, constant or docstring (except deleting the stub lines below).
- In each function you write, delete its `_ = ...` line and its `not_written(...)` call. Other stubs in the file still use `not_written`; keep its import.
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, keep its Google-style `Raises:` section and remove a `# noqa: DOC502 ...` comment on it if the body now raises directly.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
