---
id: f1ev7-checks-guide
kind: docs
risk: R0
priority: 2
steps: 25
minutes: 25
data_class: public
depends_on: [f1ev5-counts-guide]
allowed_paths:
  - docs/engineering/first-factory-run.md
checks:
  - grep -Fq 'Not the branch' docs/engineering/first-factory-run.md
  - "! grep -Fq 'Never include a real SHA' docs/engineering/first-factory-run.md"
  - python -m pytest -q tests/test_docs_frontmatter.py
---
# Say which commit the checks file needs

## Goal
The guide forbids a real commit id in the checks file, but the file can't work without one. It also doesn't say that the merged commit on `main` is meant.

## Step 1
Save this script in /tmp and run it from /work with `python3`, exactly as it is:

```python
"""Correct the paragraph about the checks file in the guide to the first run."""

from pathlib import Path

path = Path("docs/engineering/first-factory-run.md")
text = path.read_text()
start = text.index("\n## Independent checks for the ten factory merges\n")
end = text.index("## Known limits of this trial\n")
section = """## Independent checks for the ten factory merges

This optional command counts the trial's merges. Run it as the owner, in a checkout that has it:

@@@bash
~/home-ai/local-coder/.venv/bin/python scripts/local-coder/trial_evidence.py ~/home-ai/queue/ledger.json
@@@

It prints `candidates` (low-risk trial merges in the ledger), `confirmed` (those somebody checked)
and `remaining` (ten less the confirmed ones). The ledger alone confirms nothing. After checking a
merge on GitHub, add it to a private JSON file and give that file as the second argument. It holds
a list with one object per pull request:

- `pr`: its number.
- `sha`: the commit it became on `main`, all 40 characters. Not the branch's last commit.
- `ci`: `true` when the pull request's CI passed on the commit that was merged.
- `unassisted`: `true` when no frontier model built, reviewed, fixed or merged it.

Keep that file out of the repository. The command reads the two files and nothing else: it uses no
credentials and never asks GitHub. A missing or unclear file gives an error and no count. The count
says nothing about the refusal and the undo, which need their own proof.

"""
# The fences are written as @@@ here, because this script sits inside one.
path.write_text(text[:start].rstrip("\n") + "\n\n" + section.replace("@@@", "`" * 3) + text[end:])
```

## Read only these
- `sed -n 116,145p docs/engineering/first-factory-run.md`

## Boundaries
Only the listed paths. Change nothing beyond the steps. No network, no new packages, only made-up values.

## Done when
All checks pass.
