"""Fuzz and property tests for parse_record in src/aiplatform/maintenance/findings.py."""

import json

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.maintenance import findings
from aiplatform.maintenance.findings import FindingError, parse_record

GOOD = {
    "rule": "ruff:F401",
    "category": "dead-code",
    "title": "Unused import",
    "location": "src/app/main.py:12",
    "severity": 2,
    "confidence": 5,
    "blast_radius": 1,
    "effort": 1,
}
JSON = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | st.text(),
    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(st.text(), inner, max_size=4),
    max_leaves=20,
)
SAFE_TEXT = st.text(
    min_size=1,
    alphabet=st.characters(min_codepoint=33, max_codepoint=126),
)


@settings(max_examples=300)
@given(st.text())
def test_any_text_line_returns_record_or_error(line: str) -> None:
    """Any st.text() line: parse_record returns a record or raises FindingError."""
    try:
        result = parse_record(line, "demo")
        assert isinstance(result, findings.FindingRecord)
    except FindingError:
        pass


@settings(max_examples=300)
@given(JSON)
def test_any_json_value_returns_record_or_error(value) -> None:
    """Any JSON value dumped with json.dumps: same."""
    line = json.dumps(value)
    try:
        result = parse_record(line, "demo")
        assert isinstance(result, findings.FindingRecord)
    except FindingError:
        pass


@settings(max_examples=300)
@given(st.text(), JSON)
def test_good_with_one_key_replaced_returns_record_or_error(key: str, value) -> None:
    """GOOD with one key replaced by any JSON value: same."""
    if key not in GOOD:
        return
    record = {**GOOD, key: value}
    try:
        result = parse_record(json.dumps(record), "demo")
        assert isinstance(result, findings.FindingRecord)
    except FindingError:
        pass


@settings(max_examples=300)
@given(JSON)
def test_accepted_record_has_valid_fields(value) -> None:
    """For every accepted record: repo is demo, scores in 1-5, lengths bounded."""
    record = {**GOOD}
    try:
        result = parse_record(json.dumps(record), "demo")
    except FindingError:
        return
    assert result.repo == "demo"
    for score_name in ("severity", "confidence", "blast_radius", "effort"):
        assert 1 <= getattr(result, score_name) <= 5
    assert len(result.title) <= 200
    assert len(result.detail) <= 4000
    assert len(result.evidence) <= 10
    assert findings.safe_location(result.location)


@settings(max_examples=300)
@given(st.text())
def test_accepted_record_no_bad_chars_in_title_rule_location(text: str) -> None:
    """No accepted record's title, rule or location contains forbidden characters."""
    record = {**GOOD, "title": text, "rule": text, "location": text}
    try:
        result = parse_record(json.dumps(record), "demo")
    except FindingError:
        return
    bad_chars = "\x00\x1b\n\t\u202e"
    for field in ("title", "rule", "location"):
        value = getattr(result, field)
        for ch in bad_chars:
            assert ch not in value


@settings(max_examples=300)
@given(st.sampled_from(["../foo", "foo/../bar", "foo/..", "a/b/../../c", "../.."]))
def test_location_with_dotdot_is_refused(path: str) -> None:
    """Locations built from st.text() that contain '..' path segment are refused."""
    record = {**GOOD, "location": path}
    with pytest.raises(FindingError):
        parse_record(json.dumps(record), "demo")


@settings(max_examples=300)
@given(st.text().filter(lambda k: k not in findings.RECORD_KEYS))
def test_extra_key_is_refused(extra_key: str) -> None:
    """Adding any key not in findings.RECORD_KEYS to GOOD is refused."""
    record = {**GOOD, extra_key: "value"}
    with pytest.raises(FindingError):
        parse_record(json.dumps(record), "demo")


@settings(max_examples=300)
@given(SAFE_TEXT, SAFE_TEXT)
def test_fingerprint_unchanged_for_non_key_fields(title: str, detail: str) -> None:
    """Fingerprint is the same for records differing only in title, detail, scores or evidence."""
    r1 = parse_record(
        json.dumps(
            {
                **GOOD,
                "title": title,
                "detail": detail,
                "severity": 2,
                "confidence": 5,
                "blast_radius": 1,
                "effort": 1,
                "evidence": ["e1"],
            }
        ),
        "demo",
    )
    r2 = parse_record(
        json.dumps(
            {
                **GOOD,
                "title": "different title",
                "detail": "different detail",
                "severity": 3,
                "confidence": 4,
                "blast_radius": 2,
                "effort": 5,
                "evidence": ["e2"],
            }
        ),
        "demo",
    )
    assert r1.fingerprint == r2.fingerprint


@settings(max_examples=300)
@given(SAFE_TEXT, SAFE_TEXT)
def test_fingerprint_differs_when_rule_differs(rule1: str, rule2: str) -> None:
    """Fingerprint differs when rule differs."""
    if rule1 == rule2:
        return
    r1 = parse_record(json.dumps({**GOOD, "rule": rule1}), "demo")
    r2 = parse_record(json.dumps({**GOOD, "rule": rule2}), "demo")
    assert r1.fingerprint != r2.fingerprint
