"""Tests for the mirror planning module (spec 20.16)."""

import pytest

from aiplatform.personal.bridge import Reminder
from aiplatform.personal.mirror import KEY_PREFIX, Plan, Wanted, key_of, list_name, plan

ME = "Platform - Me"


def _rem(rid: str, key: str, *, title: str = "T", completed: bool = False, **kw: str) -> Reminder:
    return Reminder(
        id=rid,
        list=kw.get("list", ME),
        title=title,
        due=kw.get("due"),
        completed=completed,
        notes=KEY_PREFIX + key,
    )


def test_list_name() -> None:
    """list_name prefixes the display name with PLATFORM_LIST_PREFIX."""
    assert list_name("Me") == ME


def test_key_of_finds_key() -> None:
    """key_of extracts the key from a reminder's notes."""
    assert key_of(_rem("r1", "case:abc123")) == "case:abc123"


def test_key_of_none_when_no_key() -> None:
    """key_of returns None when notes have no key line."""
    assert key_of(Reminder(id="r1", list=ME, title="T", notes="other stuff")) is None


def test_key_of_empty_key_is_none() -> None:
    """A key line with nothing after the prefix is not a key (review finding on C2b)."""
    assert key_of(Reminder(id="r1", list=ME, title="T", notes=KEY_PREFIX + "  ")) is None


def test_key_of_multi_line() -> None:
    """key_of finds the key on any line of a multi-line note."""
    notes = "first line\n" + KEY_PREFIX + "case:xyz\nthird line"
    assert key_of(Reminder(id="r1", list=ME, title="T", notes=notes)) == "case:xyz"


def test_key_of_strips_spaces() -> None:
    """key_of strips spaces from the extracted key."""
    assert key_of(_rem("r1", "  case:abc  ")) == "case:abc"


def test_plan_empty() -> None:
    """plan([], []) is empty."""
    assert plan([], []) == Plan(upserts=(), deletes=(), completed=())


def test_wanted_key_no_existing_creates_new() -> None:
    """A wanted key with no existing reminder creates a new platform reminder."""
    result = plan([Wanted("case:abc", ME, "T", "2026-01-01")], [])
    assert result == Plan(
        upserts=(_rem("", "case:abc", due="2026-01-01"),), deletes=(), completed=()
    )


def test_wanted_key_completed_reminder() -> None:
    """A wanted key whose reminder is completed goes into completed, no upsert."""
    result = plan([Wanted("case:abc", ME, "Other", None)], [_rem("r1", "case:abc", completed=True)])
    assert result == Plan(upserts=(), deletes=(), completed=("case:abc",))


@pytest.mark.parametrize(
    "wanted",
    [
        Wanted("case:abc", ME, "New", None),
        Wanted("case:abc", ME, "T", "2026-01-01"),
        Wanted("case:abc", "Platform - Mom", "T", None),
    ],
)
def test_wanted_key_open_differs_upserts(wanted: Wanted) -> None:
    """An open reminder that differs in title, due or list is updated in place, notes kept."""
    current = Reminder(id="r1", list=ME, title="T", notes="hello\n" + KEY_PREFIX + "case:abc")
    result = plan([wanted], [current])
    expected = Reminder(
        id="r1", list=wanted.list, title=wanted.title, due=wanted.due, notes=current.notes
    )
    assert result == Plan(upserts=(expected,), deletes=(), completed=())


def test_unchanged_reminder_needs_nothing() -> None:
    """An open reminder that matches what is wanted gives an empty plan."""
    result = plan([Wanted("case:abc", ME, "T", None)], [_rem("r1", "case:abc")])
    assert result == Plan(upserts=(), deletes=(), completed=())


def test_stale_open_platform_reminder_deleted() -> None:
    """An open platform reminder whose key is not wanted gets its id in deletes."""
    assert plan([], [_rem("r1", "case:old")]).deletes == ("r1",)


def test_stale_completed_platform_reminder_left_alone() -> None:
    """A completed platform reminder whose key is not wanted is left alone."""
    result = plan([], [_rem("r1", "case:old", completed=True)])
    assert result == Plan(upserts=(), deletes=(), completed=())


def test_unkeyed_platform_reminder_ignored() -> None:
    """A reminder in a platform list without a key is never deleted."""
    assert plan([], [Reminder(id="r1", list=ME, title="Mine")]).deletes == ()


def test_duplicate_existing_same_key_keeps_first() -> None:
    """If two existing reminders carry the same key, keep the first and delete the other's id."""
    result = plan(
        [Wanted("case:abc", ME, "T", None)], [_rem("r1", "case:abc"), _rem("r2", "case:abc")]
    )
    assert result == Plan(upserts=(), deletes=("r2",), completed=())


def test_duplicate_of_completed_first() -> None:
    """A completed first copy still wins: its key is completed and the open copy is deleted."""
    existing = [_rem("r1", "case:abc", completed=True), _rem("r2", "case:abc")]
    result = plan([Wanted("case:abc", ME, "T", None)], existing)
    assert result == Plan(upserts=(), deletes=("r2",), completed=("case:abc",))


def test_duplicate_wanted_same_key_first_wins() -> None:
    """If wanted holds the same key twice, only the first counts."""
    wanted = [Wanted("case:abc", ME, "First", "2026-01-01"), Wanted("case:abc", ME, "Second", None)]
    result = plan(wanted, [])
    assert result.upserts == (_rem("", "case:abc", title="First", due="2026-01-01"),)


def test_keyed_reminder_in_owners_list_ignored() -> None:
    """A keyed reminder in the Owner's list 'Groceries' with a wanted key is ignored."""
    groceries = _rem("g1", "case:abc", title="Milk", list="Groceries")
    result = plan([Wanted("case:abc", ME, "T", None)], [groceries])
    assert result == Plan(upserts=(_rem("", "case:abc"),), deletes=(), completed=())


def test_wanted_outside_platform_list_refused() -> None:
    """A wanted item in an Owner list is refused (review finding on C2b)."""
    with pytest.raises(ValueError, match="Groceries"):
        plan([Wanted("case:abc", "Groceries", "T", None)], [])


def test_two_open_platform_reminders_one_key_wanted() -> None:
    """Two open platform reminders with one key wanted: first gets update, second in deletes."""
    existing = [_rem("r1", "case:abc", title="Old"), _rem("r2", "case:abc", title="Old")]
    result = plan([Wanted("case:abc", ME, "New", None)], existing)
    assert result == Plan(
        upserts=(_rem("r1", "case:abc", title="New"),), deletes=("r2",), completed=()
    )


def test_two_open_platform_reminders_one_key_not_wanted() -> None:
    """Two open platform reminders with one key that is not wanted: both ids in deletes."""
    assert plan([], [_rem("r1", "case:abc"), _rem("r2", "case:abc")]).deletes == ("r1", "r2")


def test_full_round() -> None:
    """A full round: one new, one unchanged, one changed due, one completed, one stale."""
    existing = [
        _rem("r1", "case:unchanged", title="Unchanged", due="2026-01-01"),
        _rem("r2", "case:changed_due", title="Changed", due="2025-01-01"),
        _rem("r3", "case:completed", title="Done", completed=True),
        _rem("r4", "case:stale", title="Stale"),
        _rem("r5", "case:old_completed", title="Old Done", completed=True),
    ]
    wanted = [
        Wanted("case:unchanged", ME, "Unchanged", "2026-01-01"),
        Wanted("case:changed_due", ME, "Changed", "2026-02-01"),
        Wanted("case:completed", ME, "Done", None),
        Wanted("case:new", ME, "New Item", "2026-03-01"),
    ]
    assert plan(wanted, existing) == Plan(
        upserts=(
            _rem("r2", "case:changed_due", title="Changed", due="2026-02-01"),
            _rem("", "case:new", title="New Item", due="2026-03-01"),
        ),
        deletes=("r4",),
        completed=("case:completed",),
    )
