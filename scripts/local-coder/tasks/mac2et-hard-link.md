---
id: mac2et-hard-link
kind: rework
risk: R2
priority: 1
steps: 20
minutes: 20
data_class: public
depends_on: [mac2ct-destination-links]
allowed_paths:
  - tests/aiplatform/test_mac2ct_destination_links.py
checks:
  - python -m pytest -q --tb=short tests/aiplatform/test_mac2ct_destination_links.py > /tmp/mac2et.txt; test $? -eq 1
  - grep -Fq "assert ['kept', 'kep" /tmp/mac2et.txt
  - ruff check tests/aiplatform/test_mac2ct_destination_links.py
  - ruff format --check tests/aiplatform/test_mac2ct_destination_links.py
---
# Make the hard link with a call that Python still has

## Goal
The test stops at `Path.link_to`, which Python 3.12 removed, so it could never pass. It also does not check that the hard link stays the same file. The test must still fail on today's `keep_originals`, but at its assertion about the output. Run this script:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_mac2ct_destination_links.py")
text = path.read_text()
edits = [
    ('"overwrite.py").link_to(', '"overwrite.py").hardlink_to('),
    (
        '    assert (kept / "overwrite.py").is_file()\n'
        '    assert not (kept / "overwrite.py").is_symlink()\n',
        '    assert (kept / "overwrite.py").samefile(private / "value")\n'
        '    assert not (kept / "overwrite.py").is_symlink()\n'
        '    assert (kept / "dest").is_symlink()\n',
    ),
]
for old, new in edits:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text)
```

## Read only these
- `sed -n 13,41p tests/aiplatform/test_mac2ct_destination_links.py`

## Boundaries
Only the listed path. Change nothing else, and do not change `lead.py`. No network, no new packages.

## Done when
All checks pass.
