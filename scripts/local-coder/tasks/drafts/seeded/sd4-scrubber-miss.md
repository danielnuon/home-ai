---
id: sd4-scrubber-miss
kind: docs
priority: 35
steps: 90
minutes: 60
data_class: public
allowed_paths:
  - docs/quality/seeded-defects/sd4-scrubber-miss/
checks:
  - ls scripts/local-coder/tasks/drafts/seeded/*.md
  - python -c "import glob, sys; sys.path.insert(0, 'scripts/local-coder'); import task_queue; [task_queue.parse_front(open(f).read())['allowed_paths'] for f in glob.glob('scripts/local-coder/tasks/drafts/seeded/*.md')]"
---
# Seeded defects: scrubber miss

## Goal
Create 3 fixtures under `docs/quality/seeded-defects/sd4-scrubber-miss/` that reintroduce
the scrubber miss bug from commit c9ed0c6.

## Fixtures to create

### 1. `docs/quality/seeded-defects/sd4-scrubber-miss/defect.diff`
A unified diff against `src/aiplatform/inference/scrubber.py` that reintroduces the
scrubber miss: the `_name_pattern` function builds a regex from known names but fails
to escape special regex characters in the name parts, so a name like "Dr. Smith" matches
"DrXSmith" as well.

### 2. `docs/quality/seeded-defects/sd4-scrubber-miss/bug.md`
One paragraph: the scrubber's `_name_pattern` function joins name parts with `\s+` but
does not use `re.escape` on each part, so special regex characters in names (like dots,
hyphens, or parentheses) are interpreted as regex metacharacters. This causes false
negatives when a name contains characters that alter the regex matching behavior.

### 3. `docs/quality/seeded-defects/sd4-scrubber-miss/meta.json`
```json
{"id": "sd4-scrubber-miss", "path": "src/aiplatform/inference/scrubber.py", "commit_fixed": "c9ed0c6", "test": "test_scan_known_names"}
```

## Rules
- Write no function bodies. The diffs must be valid unified diffs that `git apply --check`
  accepts.
- `bug.md` is exactly one paragraph.
- `meta.json` has exactly the four keys listed above.
- Standard library only. No network.
