"""Tests for owner corrections as routing rules (spec 20.12)."""

import json
import sqlite3

import pytest

from aiplatform.personal import store
from aiplatform.personal.rules import Route, add_correction, correct_case, route_for, sender_key

NOW = "2026-12-05T08:00:00Z"
LATER = "2026-12-06T08:00:00Z"


@pytest.fixture
def records() -> store.Records:
    """A store with principals owner and mom, and one email case c1 for owner."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    store.migrate(conn)
    recs = store.Records(conn)
    recs.insert(
        "principals", {"id": "owner", "display_name": "Me", "relationship": "self"}, actor="t"
    )
    recs.insert(
        "principals", {"id": "mom", "display_name": "Mom", "relationship": "parent"}, actor="t"
    )
    recs.insert(
        "cases",
        {
            "id": "c1",
            "domain": "calendar",
            "principal": "owner",
            "title": "Bill",
            "source": "email",
            "created": NOW,
            "updated": NOW,
        },
        actor="t",
    )
    return recs


@pytest.mark.parametrize(
    ("sender", "key"),
    [
        ("Ann <Ann@X.org>", "ann@x.org"),
        (" BOB@y.com ", "bob@y.com"),
        ("alice@z.org", "alice@z.org"),
        ('"A <b>" < C@D.org >', "c@d.org"),
        ("Ann <ann@x.org", "ann <ann@x.org"),
    ],
)
def test_sender_key(sender: str, key: str) -> None:
    """sender_key takes the last bracketed address, stripped and lower-cased."""
    assert sender_key(sender) == key


@pytest.mark.parametrize(
    ("kind", "match", "result", "message"),
    [
        ("bad", {"sender": "a@b.com"}, {"principal": "x"}, "kind must be one of"),
        ("routing", {"sender": "a@b.com", "sender_domain": "b.com"}, {"principal": "x"}, "one key"),
        ("routing", {"subject": "x"}, {"principal": "x"}, "one key"),
        ("routing", {"sender": ""}, {"principal": "x"}, "non-empty strings"),
        ("routing", {"sender": "a@b.com"}, {"principal": " "}, "non-empty strings"),
        ("routing", {"sender": "a@b.com"}, {"category": "x"}, "a routing result takes keys"),
        ("categorization", {"sender": "a@b.com"}, {"principal": "x"}, "a categorization result"),
        ("categorization", {"sender": "a@b.com"}, {}, "a categorization result"),
        ("routing", {"sender": "a@b.com"}, {}, "a routing result takes keys"),
    ],
)
def test_add_correction_refuses(
    records: store.Records, kind: str, match: dict[str, str], result: dict[str, str], message: str
) -> None:
    """add_correction raises ValueError for each malformed correction and stores nothing."""
    with pytest.raises(ValueError, match=message):
        add_correction(records, kind, match, result, NOW)
    assert records.conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0] == 0


def test_add_correction_inserts(records: store.Records) -> None:
    """add_correction stores a lower-cased match, source, confirmed 0, created and history."""
    rule_id = add_correction(records, "routing", {"sender": "A@B.com"}, {"principal": "mom"}, NOW)
    row = records.get("rules", rule_id)
    assert row is not None
    assert json.loads(row["match_json"]) == {"sender": "a@b.com"}
    assert (row["source"], row["confirmed"], row["created"]) == ("owner_correction", 0, NOW)
    assert [h["actor"] for h in records.history("rules", rule_id)] == ["owner"]


def test_add_correction_same_match_updates_row(records: store.Records) -> None:
    """A second correction with the same match merges into the same row and resets confirmed."""
    first = add_correction(records, "routing", {"sender": "a@b.com"}, {"principal": "x"}, NOW)
    records.update("rules", first, {"confirmed": 1}, actor="owner")
    again = add_correction(records, "routing", {"sender": "A@b.com"}, {"domain": "home"}, LATER)
    assert again == first
    row = records.get("rules", first)
    assert row is not None
    assert json.loads(row["result_json"]) == {"domain": "home", "principal": "x"}
    assert row["confirmed"] == 0
    assert records.conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0] == 1


def test_same_match_different_kind_is_a_new_rule(records: store.Records) -> None:
    """A categorization and a routing rule for one sender are separate rows."""
    a = add_correction(records, "routing", {"sender": "a@b.com"}, {"principal": "mom"}, NOW)
    b = add_correction(records, "categorization", {"sender": "a@b.com"}, {"category": "bill"}, NOW)
    assert a != b
    assert route_for(records, "a@b.com") == Route("mom", None, "bill")


def test_route_for_no_rules(records: store.Records) -> None:
    """route_for with no rules gives Route()."""
    assert route_for(records, "a@b.com") == Route()


@pytest.mark.parametrize("sender_first", [True, False])
def test_sender_rule_beats_domain_rule(records: store.Records, sender_first: bool) -> None:
    """A sender rule beats a domain rule whichever was made first."""
    rules = [
        ({"sender": "a@b.com"}, "by_sender"),
        ({"sender_domain": "b.com"}, "by_domain"),
    ]
    times = [NOW, LATER] if sender_first else [LATER, NOW]
    for (match, principal), when in zip(rules, times, strict=True):
        add_correction(records, "routing", match, {"principal": principal}, when)
    assert route_for(records, "a@b.com").principal == "by_sender"
    assert route_for(records, "z@b.com").principal == "by_domain"


def test_domain_rule_fills_field_sender_rule_leaves_out(records: store.Records) -> None:
    """The domain rule still fills a field the sender rule leaves out."""
    add_correction(records, "routing", {"sender_domain": "b.com"}, {"domain": "home"}, NOW)
    add_correction(records, "routing", {"sender": "a@b.com"}, {"principal": "mom"}, NOW)
    assert route_for(records, "a@b.com") == Route("mom", "home", None)


def test_later_domain_correction_wins(records: store.Records) -> None:
    """A later correction for the same domain overrides the earlier one's field."""
    add_correction(records, "routing", {"sender_domain": "b.com"}, {"principal": "first"}, NOW)
    add_correction(records, "routing", {"sender_domain": "b.com"}, {"principal": "mom"}, LATER)
    assert route_for(records, "a@b.com").principal == "mom"


def test_route_for_sender_key_case_insensitive(records: store.Records) -> None:
    """route_for('Ann <ANN@x.org>') matches a rule stored for 'ann@x.org'."""
    add_correction(records, "routing", {"sender": "ann@x.org"}, {"principal": "mom"}, NOW)
    assert route_for(records, "Ann <ANN@x.org>").principal == "mom"


def test_route_for_domain_rule_bracketed_sender(records: store.Records) -> None:
    """route_for on 'Bob <bob@X.org>' uses a domain rule stored for x.org."""
    add_correction(records, "routing", {"sender_domain": "X.org"}, {"principal": "mom"}, NOW)
    assert route_for(records, "Bob <bob@X.org>").principal == "mom"
    assert route_for(records, "bob@sub.x.org").principal is None


def test_sender_domain_no_at_sign(records: store.Records) -> None:
    """A sender_domain rule never matches a sender with no @."""
    add_correction(records, "routing", {"sender_domain": "b.com"}, {"principal": "x"}, NOW)
    assert route_for(records, "b.com") == Route()
    assert route_for(records, "not-an-email") == Route()


def test_correct_case_changes_only_named_field(records: store.Records) -> None:
    """correct_case changes only the named field and keeps an owner history row for it."""
    correct_case(records, "c1", "a@b.com", NOW, principal="mom")
    case = records.get("cases", "c1")
    assert case is not None
    assert (case["principal"], case["domain"]) == ("mom", "calendar")
    last = records.history("cases", "c1")[-1]
    assert last["actor"] == "owner"
    assert last["before"]["principal"] == "owner"
    assert last["after"]["principal"] == "mom"


def test_correct_case_routes_next_message(records: store.Records) -> None:
    """The returned rule routes the next message from that sender to the new principal."""
    rule_id = correct_case(records, "c1", "Ann <ANN@b.com>", NOW, principal="mom", domain="home")
    row = records.get("rules", rule_id)
    assert row is not None
    assert json.loads(row["match_json"]) == {"sender": "ann@b.com"}
    assert route_for(records, "ann@b.com") == Route("mom", "home", None)


def test_correct_case_neither_field_raises(records: store.Records) -> None:
    """correct_case with neither field raises and changes nothing."""
    with pytest.raises(ValueError, match="a correction names a principal, a domain or both"):
        correct_case(records, "c1", "a@b.com", NOW)
    assert records.conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0] == 0


def test_two_corrections_same_now_different_senders(records: store.Records) -> None:
    """Two corrections at the same time for different senders make two rules."""
    first = add_correction(records, "routing", {"sender": "a@b.com"}, {"principal": "x"}, NOW)
    second = add_correction(records, "routing", {"sender": "c@d.com"}, {"principal": "y"}, NOW)
    assert first != second
