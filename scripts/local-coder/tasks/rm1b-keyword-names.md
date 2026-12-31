---
id: rm1b-keyword-names
kind: tests
risk: R0
priority: 1
steps: 25
minutes: 20
data_class: public
allowed_paths:
  - tests/aiplatform/test_rm1_signatures.py
checks:
  - python -m pytest -q tests/aiplatform/test_rm1_signatures.py
  - grep -Fq keyword.iskeyword tests/aiplatform/test_rm1_signatures.py
  - ruff check tests/aiplatform/test_rm1_signatures.py
  - ruff format --check tests/aiplatform/test_rm1_signatures.py
---
# Keep Python keywords out of the made-up function names

## Goal
`test_hypothesis_simple_name` makes up a function name and expects it to parse. Now and then it makes up a keyword such as `is`, and `def is():` is a syntax error, so the test fails by chance. Leave keywords out. Run this script:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_rm1_signatures.py")
text = path.read_text()
edits = [
    (
        "import sys\nfrom pathlib import Path\n",
        "import keyword\nimport sys\nfrom pathlib import Path\n",
    ),
    (
        '    st.from_regex(r"[a-zA-Z_][a-zA-Z0-9_]*", fullmatch=True).filter(lambda n: not n.startswith("_"))\n',
        '    st.from_regex(r"[a-zA-Z_][a-zA-Z0-9_]*", fullmatch=True).filter(\n'
        '        lambda n: not n.startswith("_") and not keyword.iskeyword(n)\n'
        "    )\n",
    ),
]
for old, new in edits:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text)
```

## Read only these
- `sed -n 150,169p tests/aiplatform/test_rm1_signatures.py`

## Boundaries
Only the listed path. Change nothing else. No network, no new packages.

## Done when
All checks pass.
