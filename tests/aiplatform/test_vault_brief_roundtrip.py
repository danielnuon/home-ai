"""Round-trip tests: render -> parse_note -> note_groups on synthetic rows.

Exercises aiplatform.vault.migrate.render, vault.notes.parse_note and
personal.vault_brief.note_groups on in-memory rows with admin and home
domains, different principals, waiting_on_owner / waiting_on_third_party
and home obligations.  No filesystem, no SQLite, no monkeypatching.
"""

from datetime import date, timedelta

import pytest

from aiplatform.personal.brief import LOOKAHEAD_DAYS, NUDGE_DAYS
from aiplatform.personal.vault_brief import note_groups
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.migrate import MigrationError, render
from aiplatform.vault.notes import Note, parse_note

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TODAY = date(2025, 1, 15)
PRINCIPALS = {"alice": "Alice Smith", "bob": "Bob Jones"}


def _case_row(**overrides: object) -> dict:
    """Build a synthetic case row."""
    base: dict[str, object] = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": "2025-01-10T00:00",
        "next_action": "Call roofer",
        "updated": "2025-01-14T10:00:00",
    }
    base.update(overrides)
    return base


def _obligation_row(**overrides: object) -> dict:
    """Build a synthetic obligation row."""
    base: dict[str, object] = {
        "id": "o1",
        "domain": "home",
        "title": "Pay rent",
        "next_due": "2025-01-20",
        "rule": "monthly",
        "lead_days": 3,
        "updated": "2025-01-14T10:00:00",
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# 1. Basic round-trip: case in home domain
# ---------------------------------------------------------------------------


def test_case_round_trip_home() -> None:
    """A home-domain case round-trips through render and parse_note."""
    case = _case_row(id="c1", domain="home", title="Fix roof", status="open")
    rel, text = render("cases", case, asset_slugs={})
    assert rel == "notes/cases/fix-roof-c1.md"
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.type == "task"
    assert note.area == "home-yard"
    assert note.status == "active"
    assert str(note.due) == "2025-01-10"
    assert note.title == "Fix roof"
    assert note.next_action == "Call roofer"


# ---------------------------------------------------------------------------
# 2. Case with waiting_on_owner status
# ---------------------------------------------------------------------------


def test_case_waiting_on_owner() -> None:
    """waiting_on_owner maps to active status."""
    case = _case_row(
        id="c2",
        domain="home",
        title="Wait for plumber",
        status="waiting_on_owner",
    )
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.status == "active"


# ---------------------------------------------------------------------------
# 3. Case with waiting_on_third_party status
# ---------------------------------------------------------------------------


def test_case_waiting_on_third_party() -> None:
    """waiting_on_third_party maps to waiting status."""
    case = _case_row(
        id="c3",
        domain="home",
        title="Wait for supplier",
        status="waiting_on_third_party",
    )
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.status == "waiting"


# ---------------------------------------------------------------------------
# 4. Admin domain case
# ---------------------------------------------------------------------------


def test_case_admin_domain() -> None:
    """An admin-domain case maps to the family-admin area."""
    case = _case_row(id="c4", domain="admin", title="Board meeting")
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.area == "family-admin"


# ---------------------------------------------------------------------------
# 5. Obligation round-trip in home domain
# ---------------------------------------------------------------------------


def test_obligation_round_trip_home() -> None:
    """A home-domain obligation round-trips through render and parse_note."""
    ob = _obligation_row(id="o1", domain="home", title="Pay rent")
    rel, text = render("obligations", ob, asset_slugs={})
    assert rel == "notes/obligations/pay-rent-o1.md"
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.type == "obligation"
    assert note.area == "home-yard"
    assert str(note.due) == "2025-01-20"
    assert note.repeat == "monthly"
    assert note.lead_days == 3


# ---------------------------------------------------------------------------
# 6. note_groups: due case appears in due_cases
# ---------------------------------------------------------------------------


def test_due_case_in_due_cases() -> None:
    """A case due on or before today appears in due_cases."""
    case = _case_row(id="c1", domain="home", title="Buy milk", due="2025-01-15T00:00")
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    rows = [("alice", note, None)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    assert len(groups) == 1
    assert len(groups[0].due_cases) == 1
    assert groups[0].due_cases[0].title == "Buy milk"
    assert groups[0].due_cases[0].when == "2025-01-15"
    assert groups[0].due_cases[0].ref == "buy-milk-c1.md"
    assert groups[0].due_cases[0].domain == "home-yard"


# ---------------------------------------------------------------------------
# 7. note_groups: obligation due within lookahead appears
# ---------------------------------------------------------------------------


def test_obligation_within_lookahead() -> None:
    """An obligation due within LOOKAHEAD_DAYS appears in obligations."""
    future = TODAY + timedelta(days=LOOKAHEAD_DAYS)
    ob = _obligation_row(
        id="o1",
        domain="home",
        title="Pay rent",
        next_due=future.isoformat(),
    )
    rel, text = render("obligations", ob, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    rows = [("alice", note, None)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    assert len(groups) == 1
    assert len(groups[0].obligations) == 1
    assert groups[0].obligations[0].title == "Pay rent"


# ---------------------------------------------------------------------------
# 8. note_groups: obligation due beyond lookahead is absent
# ---------------------------------------------------------------------------


def test_obligation_beyond_lookahead_absent() -> None:
    """An obligation due beyond LOOKAHEAD_DAYS does not appear."""
    future = TODAY + timedelta(days=LOOKAHEAD_DAYS + 1)
    ob = _obligation_row(
        id="o1",
        domain="home",
        title="Pay rent",
        next_due=future.isoformat(),
    )
    rel, text = render("obligations", ob, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    rows = [("alice", note, None)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    # No items means no groups at all
    assert groups == ()


# ---------------------------------------------------------------------------
# 9. note_groups: nudge after NUDGE_DAYS waiting
# ---------------------------------------------------------------------------


def test_nudge_after_nudge_days() -> None:
    """A task waiting NUDGE_DAYS or more appears in nudges."""
    case = _case_row(id="c1", domain="home", title="Waiting task", status="waiting_on_owner")
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    waiting_since = TODAY - timedelta(days=NUDGE_DAYS)
    rows = [("alice", note, waiting_since)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    assert len(groups) == 1
    assert len(groups[0].nudges) == 1
    assert groups[0].nudges[0].title == "Waiting task"


# ---------------------------------------------------------------------------
# 10. note_groups: nudge before NUDGE_DAYS absent
# ---------------------------------------------------------------------------


def test_nudge_before_nudge_days_absent() -> None:
    """A task waiting fewer than NUDGE_DAYS does not appear in nudges."""
    case = _case_row(id="c1", domain="home", title="Waiting task", status="waiting_on_owner")
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    waiting_since = TODAY - timedelta(days=NUDGE_DAYS - 1)
    rows = [("alice", note, waiting_since)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    assert len(groups) == 1
    assert groups[0].nudges == ()


# ---------------------------------------------------------------------------
# 11. note_groups: away keeps only due_cases
# ---------------------------------------------------------------------------


def test_away_keeps_only_due_cases() -> None:
    """When away=True, nudges are not kept."""
    case = _case_row(id="c1", domain="home", title="Waiting task", status="waiting_on_owner")
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    waiting_since = TODAY - timedelta(days=NUDGE_DAYS)
    rows = [("alice", note, waiting_since)]
    groups = note_groups(rows, PRINCIPALS, TODAY, away=True)
    assert len(groups) == 1
    assert groups[0].nudges == ()


# ---------------------------------------------------------------------------
# 12. note_groups: closed type excluded
# ---------------------------------------------------------------------------


def test_closed_type_excluded() -> None:
    """A closed-type note produces no items."""
    # Construct a Note directly with a closed type since render always
    # produces type "task" for cases.
    note = Note(
        rel="tasks/closed.md",
        cls=DataClass.INTERNAL,
        type="done",
        title="Done task",
        area="home-yard",
        due=TODAY,
    )
    rows = [("alice", note, None)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    assert groups == ()


# ---------------------------------------------------------------------------
# 13. note_groups: unknown principal rejected
# ---------------------------------------------------------------------------


def test_unknown_principal_rejected() -> None:
    """An unknown principal id raises ValueError."""
    case = _case_row(id="c1", domain="home", title="Task")
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    rows = [("charlie", note, None)]
    with pytest.raises(ValueError, match="unknown principal id"):
        note_groups(rows, PRINCIPALS, TODAY)


# ---------------------------------------------------------------------------
# 14. note_groups: bill absence (no finance domain in this slice)
# ---------------------------------------------------------------------------


def test_no_bills_in_vault_brief() -> None:
    """Vault brief groups have no bills for task/obligation notes."""
    case = _case_row(id="c1", domain="home", title="Task", due="2025-01-15T00:00")
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    rows = [("alice", note, None)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    assert len(groups) == 1
    assert groups[0].bills == ()


# ---------------------------------------------------------------------------
# 15. Generator vs reversed input
# ---------------------------------------------------------------------------


def test_generator_vs_reversed_input() -> None:
    """A generator of rows and a reversed list produce the same groups."""
    rows_list = []
    for i, (pid, title, due) in enumerate(
        [
            ("alice", "Task A", "2025-01-15T00:00"),
            ("bob", "Task B", "2025-01-16T00:00"),
            ("alice", "Task C", "2025-01-17T00:00"),
        ]
    ):
        case = _case_row(id=f"c{i}", domain="home", title=title, due=due)
        rel, text = render("cases", case, asset_slugs={})
        note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
        rows_list.append((pid, note, None))

    # Generator version
    def gen_rows():
        yield from rows_list

    groups_gen = note_groups(gen_rows(), PRINCIPALS, TODAY)

    # Reversed list version
    groups_rev = note_groups(list(reversed(rows_list)), PRINCIPALS, TODAY)

    # Both should have the same groups (ordered by principals mapping)
    assert len(groups_gen) == len(groups_rev)
    for g1, g2 in zip(groups_gen, groups_rev, strict=False):
        assert g1.principal == g2.principal
        assert g1.display_name == g2.display_name
        assert g1.due_cases == g2.due_cases
        assert g1.obligations == g2.obligations
        assert g1.nudges == g2.nudges


# ---------------------------------------------------------------------------
# 16. Restricted domain raises MigrationError
# ---------------------------------------------------------------------------


def test_restricted_domain_raises() -> None:
    """A restricted domain raises MigrationError in render."""
    case = _case_row(id="c1", domain="restricted", title="Secret task")
    with pytest.raises(MigrationError, match="restricted domain"):
        render("cases", case, asset_slugs={})


# ---------------------------------------------------------------------------
# 17. Multiple principals produce multiple groups
# ---------------------------------------------------------------------------


def test_multiple_principals_multiple_groups() -> None:
    """Rows for two principals produce two groups."""
    case_a = _case_row(id="c1", domain="home", title="Task A", due="2025-01-15T00:00")
    case_b = _case_row(id="c2", domain="home", title="Task B", due="2025-01-15T00:00")
    rel_a, text_a = render("cases", case_a, asset_slugs={})
    note_a = parse_note(text_a, rel=rel_a, cls=DataClass.INTERNAL)
    rel_b, text_b = render("cases", case_b, asset_slugs={})
    note_b = parse_note(text_b, rel=rel_b, cls=DataClass.INTERNAL)
    rows = [("alice", note_a, None), ("bob", note_b, None)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    assert len(groups) == 2
    assert groups[0].principal == "alice"
    assert groups[1].principal == "bob"


# ---------------------------------------------------------------------------
# 18. Obligation due exactly on lookahead boundary
# ---------------------------------------------------------------------------


def test_obligation_on_lookahead_boundary() -> None:
    """An obligation due exactly LOOKAHEAD_DAYS away appears."""
    future = TODAY + timedelta(days=LOOKAHEAD_DAYS)
    ob = _obligation_row(
        id="o1",
        domain="home",
        title="Rent due",
        next_due=future.isoformat(),
    )
    rel, text = render("obligations", ob, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    rows = [("alice", note, None)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    assert len(groups) == 1
    assert len(groups[0].obligations) == 1


# ---------------------------------------------------------------------------
# 19. Obligation due one day beyond lookahead boundary absent
# ---------------------------------------------------------------------------


def test_obligation_one_beyond_lookahead() -> None:
    """An obligation due LOOKAHEAD_DAYS+1 away does not appear."""
    future = TODAY + timedelta(days=LOOKAHEAD_DAYS + 1)
    ob = _obligation_row(
        id="o1",
        domain="home",
        title="Rent due",
        next_due=future.isoformat(),
    )
    rel, text = render("obligations", ob, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    rows = [("alice", note, None)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    # No items means no groups at all
    assert groups == ()


# ---------------------------------------------------------------------------
# 20. Reference path is the file name from rel
# ---------------------------------------------------------------------------


def test_ref_is_filename() -> None:
    """The Item.ref is the file name extracted from rel."""
    case = _case_row(id="c1", domain="home", title="Buy milk", due="2025-01-15T00:00")
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    rows = [("alice", note, None)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    assert groups[0].due_cases[0].ref == "buy-milk-c1.md"


# ---------------------------------------------------------------------------
# 21. Obligation with asset slug
# ---------------------------------------------------------------------------


def test_obligation_with_asset_slug() -> None:
    """An obligation with an asset_id gets the asset slug in front matter."""
    ob = _obligation_row(
        id="o1",
        domain="home",
        title="Car insurance",
        next_due="2025-02-01",
    )
    ob["asset_id"] = "a1"
    rel, text = render("obligations", ob, asset_slugs={"a1": "honda-crv"})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.asset == "honda-crv"


# ---------------------------------------------------------------------------
# 22. Empty principal id rejected
# ---------------------------------------------------------------------------


def test_empty_principal_rejected() -> None:
    """A blank principal id raises ValueError."""
    case = _case_row(id="c1", domain="home", title="Task")
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    rows = [("", note, None)]
    with pytest.raises(ValueError, match="blank principal id"):
        note_groups(rows, PRINCIPALS, TODAY)


# ---------------------------------------------------------------------------
# 23. Duplicate note rejected
# ---------------------------------------------------------------------------


def test_duplicate_note_rejected() -> None:
    """A duplicate (cls, rel) pair raises ValueError."""
    case = _case_row(id="c1", domain="home", title="Task")
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    rows = [("alice", note, None), ("alice", note, None)]
    with pytest.raises(ValueError, match="duplicate note"):
        note_groups(rows, PRINCIPALS, TODAY)


# ---------------------------------------------------------------------------
# 24. Due case in the past is in due_cases
# ---------------------------------------------------------------------------


def test_past_due_case() -> None:
    """A case with a past due date appears in due_cases."""
    past = TODAY - timedelta(days=5)
    case = _case_row(id="c1", domain="home", title="Past task", due=past.isoformat() + "T00:00")
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    rows = [("alice", note, None)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    assert len(groups) == 1
    assert len(groups[0].due_cases) == 1


# ---------------------------------------------------------------------------
# 25. Due case in the future is not in due_cases
# ---------------------------------------------------------------------------


def test_future_due_case_not_in_due_cases() -> None:
    """A case with a future due date does not appear in due_cases."""
    future = TODAY + timedelta(days=5)
    case = _case_row(id="c1", domain="home", title="Future task", due=future.isoformat() + "T00:00")
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    rows = [("alice", note, None)]
    groups = note_groups(rows, PRINCIPALS, TODAY)
    # No items means no groups at all
    assert groups == ()
