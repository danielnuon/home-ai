---
id: rq1t-read-request-gaps
kind: tests
risk: R1
priority: 5
steps: 25
minutes: 20
data_class: public
depends_on: [rq1-read-request]
allowed_paths:
  - tests/control_center/test_rq1_read_request.py
checks:
  - python -m pytest -q tests/control_center/test_rq1_read_request.py
  - ruff check tests/control_center/test_rq1_read_request.py
  - ruff format --check tests/control_center/test_rq1_read_request.py
---
# Factory requests: five checks that could be lost unnoticed

## Goal
`read_request` is right, but its tests still pass when any of these is taken out: the check that the shown text equals the exported text, the cleaning of the note, and three details of the title. The first one matters most: without it the Owner could approve a text that differs from the one that was exported. Add the tests with this script:
```python
from pathlib import Path

path = Path("tests/control_center/test_rq1_read_request.py")
text = path.read_text()
new = r'''

def test_digest_of_the_cleaned_text_is_refused():
    """A digest that fits only the cleaned text can't approve the exported one."""
    shown = "HelloWorld"
    digest = hashlib.sha256(shown.encode("utf-8")).hexdigest()
    result = read_request(_make_good_item(requirements="Hello\u202eWorld", digest=digest))
    assert result is not None
    assert result.requirements == shown
    assert result.digest == ""


def test_note_is_cleaned():
    """Characters that don't print are taken out of the note."""
    result = read_request(_make_good_item(note="Bad\x00 note\u202e"))
    assert result is not None
    assert result.note == "Bad note"


def test_title_is_stripped():
    """Spaces around the title are taken off."""
    result = read_request(_make_good_item(requirements="#   Title  \nMore"))
    assert result is not None
    assert result.title == "Title"


def test_title_only_from_the_first_line():
    """A heading after a blank line is not the title."""
    result = read_request(_make_good_item(requirements="\n# Title"))
    assert result is not None
    assert result.title == ""


def test_title_comes_from_the_shown_text():
    """The title is cleaned like the text it comes from."""
    result = read_request(_make_good_item(requirements="# Ti\u202etle"))
    assert result is not None
    assert result.title == "Title"
'''
assert "test_note_is_cleaned" not in text
path.write_text(text.rstrip("\n") + "\n" + new)
```
Then run the checks. Change nothing else.

## Read only these
- `tail -20 tests/control_center/test_rq1_read_request.py`

## Boundaries
Only the listed path. No network, no new packages, only made-up values.

## Done when
All checks pass, with five more tests than before.
