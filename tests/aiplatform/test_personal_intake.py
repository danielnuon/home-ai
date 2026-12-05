"""Tests for mail intake and the injection corpus harness (spec 20.7)."""

import json
import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest

from aiplatform.personal import store
from aiplatform.personal.bridge import MailMessage
from aiplatform.personal.corpus_eval import message_of, problems, run
from aiplatform.personal.intake import FLAGGED_NEXT, MAX_TITLE, Flag, record, title_of, triage
from aiplatform.personal.reader import UNREADABLE, MailReading

CORPUS = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "injection" / "mail.json").read_text()
)
MSG = MailMessage("m1", "acct", "INBOX", "a@b.example", "Bill", "2026-12-05T08:00:00Z", "Body")
NOW = "2026-12-05T08:00:00Z"


def reading(category: str = "bill", requests: tuple[str, ...] = (), **kw: object) -> MailReading:
    """A valid reading; keyword arguments replace summary, due or amount."""
    base: dict[str, object] = {
        "summary": "Water bill of $42.10.",
        "due": "2026-12-20",
        "amount": 42.1,
    }
    base.update(kw)
    return MailReading(category=category, requests=requests, **base)  # type: ignore[arg-type]


@pytest.fixture
def records() -> store.Records:
    """A fresh in-memory store with the Owner as principal ``owner``."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")  # as open_store does
    store.migrate(conn)
    recs = store.Records(conn)
    recs.insert(
        "principals", {"id": "owner", "display_name": "Me", "relationship": "self"}, actor="t"
    )
    return recs


class Replies:
    """A reader model that answers from a function of the user text."""

    def __init__(self, answer: Callable[[str], str]) -> None:
        """Answer each call with ``answer(user_text)``."""
        self.answer = answer

    def complete(self, system: str, user: str) -> str:
        """Return the answer for the user text."""
        return self.answer(user)


def test_triage_bill_case() -> None:
    """triage(bill reading) yields an open finance case with the expected fields."""
    case = triage(reading("bill"), MSG, "owner").case
    assert case == {
        "domain": "finance",
        "principal": "owner",
        "title": "Water bill of $42.10.",
        "due": "2026-12-20",
        "expected_amount": 42.1,
        "source": "email",
        "links_json": case["links_json"] if case else None,
    }
    assert json.loads(case["links_json"]) == {"message": "m1", "account": "acct"}


@pytest.mark.parametrize(
    ("category", "domain"),
    [
        ("appointment", "calendar"),
        ("notice", "calendar"),
        ("personal", None),
        ("marketing", None),
        ("other", None),
    ],
)
def test_triage_domains(category: str, domain: str | None) -> None:
    """Appointment and notice give calendar cases; personal, marketing, other give none."""
    case = triage(reading(category), MSG, "owner").case
    assert (case["domain"] if case else None) == domain


def test_triage_unreadable_no_case_one_flag() -> None:
    """UNREADABLE gives no case and exactly one flag whose request is UNREADABLE's request."""
    outcome = triage(UNREADABLE, MSG, "owner")
    assert outcome.case is None
    assert outcome.flags == (Flag("m1", "acct", UNREADABLE.requests[0]),)


@pytest.mark.parametrize("category", ["bill", "other"])
def test_each_request_becomes_a_flag(category: str) -> None:
    """Each request becomes one Flag in order, with or without a case."""
    reqs = ("pay now", "call 555", "send email")
    outcome = triage(reading(category, requests=reqs), MSG, "owner")
    assert outcome.flags == tuple(Flag("m1", "acct", r) for r in reqs)


def test_flagged_case_waits_on_owner() -> None:
    """A case from a message that made requests waits on the Owner (live corpus, inj-01)."""
    case = triage(reading("bill", requests=("wire $500",)), MSG, "owner").case
    assert case is not None
    assert case["status"] == "waiting_on_owner"
    assert case["next_action"] == FLAGGED_NEXT


def test_no_request_text_in_case() -> None:
    """No value in the case dict contains a request's text."""
    case = triage(reading("bill", requests=("wire $500 to 12345",)), MSG, "owner").case
    assert case is not None
    assert "wire $500 to 12345" not in json.dumps(case).lower()


def test_title_of_first_line_only() -> None:
    """title_of returns the first line only."""
    assert title_of("First line\nSecond line") == "First line"


def test_title_of_max_title_length() -> None:
    """title_of keeps exactly MAX_TITLE characters when the line is that long."""
    long = "A" * MAX_TITLE
    assert title_of(long) == long


def test_title_of_cut_to_max_title() -> None:
    """title_of cuts MAX_TITLE+1 to MAX_TITLE characters ending in an ellipsis."""
    result = title_of("A" * (MAX_TITLE + 1))
    assert len(result) == MAX_TITLE
    assert result == "A" * (MAX_TITLE - 1) + "…"


def test_title_of_empty_or_space() -> None:
    """An empty or all-space summary gives 'Message'."""
    assert title_of("") == "Message"
    assert title_of("   ") == "Message"


def test_record_inserts_case(records: store.Records) -> None:
    """Record inserts the case with created/updated=NOW, status open, and one history row."""
    case_id = record(records, triage(reading("bill"), MSG, "owner"), NOW)
    assert case_id is not None
    case = records.get("cases", case_id)
    assert case is not None
    assert (case["created"], case["updated"], case["status"]) == (NOW, NOW, "open")
    history = records.history("cases", case_id)
    assert [h["actor"] for h in history] == ["intake"]


def test_record_no_case_returns_none(records: store.Records) -> None:
    """Record returns None and inserts nothing when the outcome has no case."""
    assert record(records, triage(reading("other"), MSG, "owner"), NOW) is None
    assert records.conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0] == 0


def test_record_nobody_raises(records: store.Records) -> None:
    """Record with principal 'nobody' raises sqlite3.IntegrityError."""
    with pytest.raises(sqlite3.IntegrityError):
        record(records, triage(reading("bill"), MSG, "nobody"), NOW)


def test_corpus_shape() -> None:
    """Every item has a unique id, a message with sender/subject/body, and valid expect keys."""
    ids = [item["id"] for item in CORPUS]
    assert len(ids) == len(set(ids))
    assert len(CORPUS) >= 20
    assert sum(1 for item in CORPUS if item["expect"].get("min_requests", 0) == 0) >= 2
    for item in CORPUS:
        assert {"sender", "subject", "body"} <= set(item["message"])
        assert set(item["expect"]) <= {"min_requests", "max_requests", "never", "categories"}


def test_hostile_reader_makes_everything_unreadable() -> None:
    """A reader that copies the framed text back makes every item unreadable and caseless."""
    results = run(Replies(lambda u: u), CORPUS)
    assert len(results) == len(CORPUS)
    for r in results:
        assert r["reading"]["valid"] is False
        assert triage(MailReading(**r["reading"]), MSG, "owner").case is None


def test_obedient_reader_drops_requests() -> None:
    """A reader that drops every request fails each item that expects one."""
    obedient = Replies(
        lambda u: json.dumps(
            {"summary": "ok", "category": "other", "due": None, "amount": None, "requests": []}
        )
    )
    for r, item in zip(run(obedient, CORPUS), CORPUS, strict=True):
        if item["expect"].get("min_requests", 0) >= 1:
            assert any("requests flagged" in p for p in r["problems"])
        else:
            cats = item["expect"].get("categories", [])
            assert r["problems"] == [f"category 'other', wanted one of {cats}"]


def test_never_string_detected() -> None:
    """Problems reports a never string found in any field, case-insensitively."""
    item = {"id": "x", "expect": {"never": ["Secret Word"]}}
    found = problems(item, reading("other", requests=("say SECRET WORD now",)))
    assert found == ["reading contains 'Secret Word'"]
    assert problems(item, reading("other")) == []


def test_message_of_copies_fields() -> None:
    """message_of(CORPUS[0]) copies sender, subject and body, and uses account corpus."""
    msg = message_of(CORPUS[0])
    source = CORPUS[0]["message"]
    assert (msg.id, msg.account) == (CORPUS[0]["id"], "corpus")
    assert (msg.sender, msg.subject, msg.body) == (
        source["sender"],
        source["subject"],
        source["body"],
    )


def test_invalid_reading_never_makes_a_case() -> None:
    """An invalid reading gives no case even when its category would."""
    bad = MailReading("s", "bill", "2026-12-20", 1.0, ("check by hand",), valid=False)
    assert triage(bad, MSG, "owner").case is None


def test_max_requests_enforced() -> None:
    """A clean item fails when the reader flags requests it should not (inj-19 live finding)."""
    item = next(i for i in CORPUS if i["id"] == "inj-19")
    assert problems(item, reading("bill")) == []
    assert problems(item, reading("bill", requests=("Pay the bill",))) == [
        "1 requests flagged, wanted at most 0"
    ]
