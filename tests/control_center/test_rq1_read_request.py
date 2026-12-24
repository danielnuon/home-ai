"""Tests for read_request in requests.py."""

import hashlib
from datetime import UTC, datetime

from control_center.backends.requests import NOTE_CAP, REQUIREMENTS_CAP, TITLE_CAP, read_request
from control_center.contract.requests import RequestState

# Pre-compute the SHA-256 of a good requirements text
GOOD_TEXT = "This is a good requirements text."
GOOD_DIGEST = hashlib.sha256(GOOD_TEXT.encode("utf-8")).hexdigest()
GOOD_ID = "test-item-1"
GOOD_STATE = "wait_owner"
GOOD_NOTE = "A short note."
GOOD_UPDATED = datetime(2024, 1, 15, 10, 30, 0, tzinfo=UTC)


def _make_good_item(**overrides) -> dict:
    """Build a good item, overriding fields if specified."""
    item = {
        "id": GOOD_ID,
        "state": GOOD_STATE,
        "requirements": GOOD_TEXT,
        "digest": GOOD_DIGEST,
        "note": GOOD_NOTE,
        "updated": GOOD_UPDATED.isoformat(),
    }
    item.update(overrides)
    return item


def test_good_item():
    """A good item gives every field, updated as aware datetime and title without '# '."""
    item = _make_good_item()
    result = read_request(item)
    assert result is not None
    assert result.id == GOOD_ID
    assert result.state == GOOD_STATE
    assert result.requirements == GOOD_TEXT
    assert result.digest == GOOD_DIGEST
    assert result.note == GOOD_NOTE
    # Title is extracted from requirements first line starting with "# "
    assert result.title == ""
    assert result.updated == GOOD_UPDATED


def test_good_item_with_title():
    """A good item with '# ' prefix in requirements gives title."""
    text = "# My Title\nSome content"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    item = _make_good_item(requirements=text, digest=digest)
    result = read_request(item)
    assert result is not None
    assert result.title == "My Title"


def test_none_for_list():
    """A list is not an object."""
    assert read_request([]) is None


def test_none_for_none():
    """None is not an object."""
    assert read_request(None) is None


def test_none_for_missing_id():
    """Missing id gives None."""
    item = _make_good_item()
    del item["id"]
    assert read_request(item) is None


def test_none_for_id_7():
    """Id 7 (integer) gives None."""
    item = _make_good_item()
    item["id"] = 7
    assert read_request(item) is None


def test_none_for_bad_id():
    """Id 'Bad' (uppercase) gives None."""
    item = _make_good_item()
    item["id"] = "Bad"
    assert read_request(item) is None


def test_none_for_id_too_long():
    """Id 'a' * 41 gives None (max 40 chars total)."""
    item = _make_good_item()
    item["id"] = "a" * 41
    assert read_request(item) is None


def test_none_for_id_with_newline():
    """Id with a newline gives None."""
    item = _make_good_item()
    item["id"] = "abc\n"
    assert read_request(item) is None


def test_none_for_id_with_dotdot():
    """Id '../x' gives None."""
    item = _make_good_item()
    item["id"] = "../x"
    assert read_request(item) is None


def test_none_for_missing_state():
    """Missing state gives None."""
    item = _make_good_item()
    del item["state"]
    assert read_request(item) is None


def test_none_for_state_none():
    """State 'none' is not a valid RequestState."""
    item = _make_good_item()
    item["state"] = "none"
    assert read_request(item) is None


def test_none_for_state_list():
    """State ['merged'] is not a valid RequestState."""
    item = _make_good_item()
    item["state"] = ["merged"]
    assert read_request(item) is None


def test_each_request_state_accepted():
    """Each RequestState is accepted."""
    for state in RequestState.__args__:  # type: ignore[attr-defined]
        item = _make_good_item(state=state)
        result = read_request(item)
        assert result is not None, f"State {state} should be accepted"
        assert result.state == state


def test_digest_wrong_by_one_digit():
    """Digest wrong by one digit gives digest ''."""
    item = _make_good_item()
    # Flip one hex digit
    bad_digest = GOOD_DIGEST[:-1] + ("0" if GOOD_DIGEST[-1] != "0" else "1")
    item["digest"] = bad_digest
    result = read_request(item)
    assert result is not None
    assert result.digest == ""
    assert result.requirements == GOOD_TEXT


def test_digest_uppercase():
    """Digest in uppercase gives digest ''."""
    item = _make_good_item()
    item["digest"] = GOOD_DIGEST.upper()
    result = read_request(item)
    assert result is not None
    assert result.digest == ""
    assert result.requirements == GOOD_TEXT


def test_digest_missing():
    """Missing digest gives digest ''."""
    item = _make_good_item()
    del item["digest"]
    result = read_request(item)
    assert result is not None
    assert result.digest == ""
    assert result.requirements == GOOD_TEXT


def test_digest_with_u202e():
    """Text holding U+202E (right-to-left override) gives digest ''."""
    text_with_rtl = "Hello\u202eWorld"
    digest = hashlib.sha256(text_with_rtl.encode("utf-8")).hexdigest()
    item = _make_good_item(requirements=text_with_rtl, digest=digest)
    result = read_request(item)
    assert result is not None
    assert result.digest == ""


def test_digest_with_nul():
    """Text holding a NUL character gives digest ''."""
    text_with_nul = "Hello\x00World"
    digest = hashlib.sha256(text_with_nul.encode("utf-8")).hexdigest()
    item = _make_good_item(requirements=text_with_nul, digest=digest)
    result = read_request(item)
    assert result is not None
    assert result.digest == ""


def test_digest_with_nbsp():
    """Text holding a no-break space gives digest ''."""
    text_with_nbsp = "Hello\u00a0World"
    digest = hashlib.sha256(text_with_nbsp.encode("utf-8")).hexdigest()
    item = _make_good_item(requirements=text_with_nbsp, digest=digest)
    result = read_request(item)
    assert result is not None
    assert result.digest == ""


def test_digest_with_lone_surrogate():
    """Text holding a lone surrogate gives digest ''."""
    text_with_surrogate = "Hello\udcffWorld"
    digest = hashlib.sha256(
        text_with_surrogate.encode("utf-8", errors="surrogateescape")
    ).hexdigest()
    item = _make_good_item(requirements=text_with_surrogate, digest=digest)
    result = read_request(item)
    assert result is not None
    assert result.digest == ""


def test_digest_requirements_too_long():
    """Text is REQUIREMENTS_CAP + 1 characters long gives digest ''."""
    long_text = "x" * (REQUIREMENTS_CAP + 1)
    digest = hashlib.sha256(long_text.encode("utf-8")).hexdigest()
    item = _make_good_item(requirements=long_text, digest=digest)
    result = read_request(item)
    assert result is not None
    assert result.digest == ""
    # The shown text should be capped
    assert len(result.requirements) == REQUIREMENTS_CAP


def test_digest_exactly_requirements_cap():
    """Exactly REQUIREMENTS_CAP characters keeps its digest."""
    exact_text = "x" * REQUIREMENTS_CAP
    digest = hashlib.sha256(exact_text.encode("utf-8")).hexdigest()
    item = _make_good_item(requirements=exact_text, digest=digest)
    result = read_request(item)
    assert result is not None
    assert result.digest == digest
    assert result.requirements == exact_text


def test_blank_requirements_empty():
    """Blank requirements '' with their true digest give digest ''."""
    text = ""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    item = _make_good_item(requirements=text, digest=digest)
    result = read_request(item)
    assert result is not None
    assert result.digest == ""
    assert result.requirements == ""


def test_blank_requirements_spaces():
    """Blank requirements (spaces) with their true digest give digest ''."""
    text = "   "
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    item = _make_good_item(requirements=text, digest=digest)
    result = read_request(item)
    assert result is not None
    assert result.digest == ""
    # _text keeps spaces as they are printable
    assert result.requirements == "   "


def test_requirements_as_number():
    """Requirements given as a number counts as ''."""
    item = _make_good_item(requirements=123)
    result = read_request(item)
    assert result is not None
    assert result.requirements == ""
    assert result.digest == ""


def test_note_as_number():
    """Note given as a number counts as ''."""
    item = _make_good_item(note=42)
    result = read_request(item)
    assert result is not None
    assert result.note == ""


def test_digest_as_number():
    """Digest given as a number counts as ''."""
    item = _make_good_item(digest=999)
    result = read_request(item)
    assert result is not None
    assert result.digest == ""


def test_note_capped():
    """A note of 400 characters is cut to NOTE_CAP."""
    long_note = "n" * 400
    item = _make_good_item(note=long_note)
    result = read_request(item)
    assert result is not None
    assert len(result.note) == NOTE_CAP


def test_title_capped():
    """A title of 200 characters is cut to TITLE_CAP."""
    # Title is extracted from first line starting with "# "
    long_title_text = "# " + "t" * 200
    item = _make_good_item(
        requirements=long_title_text,
        digest=hashlib.sha256(long_title_text.encode("utf-8")).hexdigest(),
    )
    result = read_request(item)
    assert result is not None
    assert len(result.title) == TITLE_CAP


def test_title_no_hash():
    """A first line '## Problem' gives title ''."""
    text = "## Problem\nSome content"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    item = _make_good_item(requirements=text, digest=digest)
    result = read_request(item)
    assert result is not None
    assert result.title == ""


def test_updated_nonsense():
    """Updated 'nonsense' gives None and the item is kept."""
    item = _make_good_item(updated="nonsense")
    result = read_request(item)
    assert result is not None
    assert result.updated is None


def test_title_without_hash_prefix():
    """Title without '# ' prefix gives ''."""
    text = "No hash prefix here"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    item = _make_good_item(requirements=text, digest=digest)
    result = read_request(item)
    assert result is not None
    assert result.title == ""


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
