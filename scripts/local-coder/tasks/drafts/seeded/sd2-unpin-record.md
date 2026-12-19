---
id: sd2-unpin-record
kind: docs
priority: 35
steps: 90
minutes: 60
data_class: public
allowed_paths:
  - docs/quality/seeded-defects/sd2-unpin-record/
checks:
  - ls scripts/local-coder/tasks/drafts/seeded/*.md
  - python -c "import glob, sys; sys.path.insert(0, 'scripts/local-coder'); import task_queue; [task_queue.parse_front(open(f).read())['allowed_paths'] for f in glob.glob('scripts/local-coder/tasks/drafts/seeded/*.md')]"
---
# Seeded defects: unpin of an unpinned record still writes a record

## Goal
Create 3 fixtures under `docs/quality/seeded-defects/sd2-unpin-record/` that reintroduce
the bug from commit d5cd038 where unpinned records are still written to the database.

## Fixtures to create

### 1. `docs/quality/seeded-defects/sd2-unpin-record/defect.diff`
A unified diff against `src/aiplatform/personal/finance_import.py` that reintroduces the
unpin bug: the `import_statement` function writes a transaction record even when the
`fingerprint` already exists in the database (i.e., the record is already pinned/deduped).

### 2. `docs/quality/seeded-defects/sd2-unpin-record/bug.md`
One paragraph: the dedup logic in `import_statement` checks `existing_set` for the
fingerprint but still calls `records.insert` for every row in the loop instead of only
for rows whose fingerprint is not in `existing_set`. This causes duplicate transactions
to be written when the same statement is imported twice.

### 3. `docs/quality/seeded-defects/sd2-unpin-record/meta.json`
```json
{"id": "sd2-unpin-record", "path": "src/aiplatform/personal/finance_import.py", "commit_fixed": "d5cd038", "test": "test_import_dedup"}
```

## Rules
- Write no function bodies. The diffs must be valid unified diffs that `git apply --check`
  accepts.
- `bug.md` is exactly one paragraph.
- `meta.json` has exactly the four keys listed above.
- Standard library only. No network.
