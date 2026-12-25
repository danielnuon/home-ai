"""Tests for the rules that choose which notes Atlas looks at (spec v2 15.2)."""

import sqlite3
from collections.abc import Collection, Sequence
from datetime import date

import pytest

from aiplatform.aivault import candidates
from aiplatform.aivault.candidates import Candidate, find, watch_terms
from aiplatform.vault.index import Index
from aiplatform.vault.notes import parse_note, split_front_matter

TODAY = date(2026, 12, 23)
NOW = 1_798_000_000.0
DAY = 86_400


class Vault:
    """An index in memory with made-up notes."""

    def __init__(self) -> None:
        """Start with no notes."""
        self.index = Index(sqlite3.connect(":memory:", isolation_level=None))
        self.index.migrate()

    def add(self, rel: str, body: str = "Text.", age: float = DAY, **values: object) -> None:
        """Store a note that changed ``age`` seconds ago."""
        lines = [f"{key}: {value}" for key, value in values.items()]
        text = "\n".join(["---", *lines, "---", body])
        note = parse_note(text, rel=rel, cls="internal")
        self.index.upsert(note, split_front_matter(text)[1], NOW - age)

    def find(self, watch: Sequence[str] = (), skip: Collection[str] = ()) -> list[Candidate]:
        """The candidates today."""
        return find(self.index, "internal", today=TODAY, now=NOW, watch=watch, skip=skip)

    def rules(self, watch: Sequence[str] = ()) -> dict[str, str]:
        """The rule of each candidate by path."""
        found = self.find(watch)
        assert len({one.rel for one in found}) == len(found)
        return {one.rel: one.rule for one in found}


@pytest.fixture
def vault() -> Vault:
    """An empty vault."""
    return Vault()


def test_every_rule_gives_its_detail_in_order(vault: Vault) -> None:
    """One note per rule, whatever the order of their paths."""
    vault.add("notes/a.md", "The roof has a leak.")
    vault.add("tasks/b.md", type="task", due="2026-12-24")
    vault.add("captures/c.md")
    vault.add("projects/d.md", type="project", status="waiting", age=30.5 * DAY)
    vault.add("projects/e.md", type="project", status="active")
    vault.add("obligations/f.md", type="obligation", due="2026-12-23")
    vault.add("tasks/g.md", type="task", due="2026-12-22", area="home")
    vault.add("notes/h.md", status="waiting", due="2026-12-01")
    found = vault.find(["roof leak"])
    assert [(one.rule, one.rel, one.detail) for one in found] == [
        ("waiting", "notes/h.md", "waiting since 2026-12-01"),
        ("overdue", "tasks/g.md", "was due 2026-12-22"),
        ("obligation", "obligations/f.md", "due 2026-12-23"),
        ("no_next_step", "projects/e.md", "no next step"),
        ("quiet", "projects/d.md", "no change for 30 days"),
        ("quick_note", "captures/c.md", "a quick note, not filed yet"),
        ("due_soon", "tasks/b.md", "due 2026-12-24"),
        ("watch", "notes/a.md", "on your watch list: roof leak"),
    ]
    assert tuple(one.rule for one in found) == candidates.RULES
    title = parse_note("x", rel="tasks/g.md", cls="internal").title
    assert found[1] == Candidate(
        "overdue", "internal", "tasks/g.md", title, "home", "was due 2026-12-22"
    )
    assert not found[0].area


def test_notes_of_one_rule_are_in_the_order_of_their_paths(vault: Vault) -> None:
    """The order in which they were stored doesn't matter."""
    for name in ("c", "a", "b"):
        vault.add(f"tasks/{name}.md", type="task", due="2026-12-01")
    assert [one.rel for one in vault.find()] == ["tasks/a.md", "tasks/b.md", "tasks/c.md"]


def test_waiting_comes_before_overdue_and_only_once_late(vault: Vault) -> None:
    """A late waiting task is waiting; one due today is only due soon."""
    vault.add("tasks/late.md", type="task", status="waiting", due="2026-12-22")
    vault.add("tasks/today.md", type="task", status="waiting", due="2026-12-23")
    vault.add("notes/today.md", status="waiting", due="2026-12-23")
    assert vault.rules() == {"tasks/late.md": "waiting", "tasks/today.md": "due_soon"}


@pytest.mark.parametrize("status", ["done", "dropped"])
def test_closed_notes_match_nothing_but_quick_note(vault: Vault, status: str) -> None:
    """Nothing about their dates or their age counts."""
    for kind in ("project", "task", "obligation"):
        for due in ("2026-12-01", "2026-12-23"):
            vault.add(f"notes/{kind}-{due}.md", type=kind, status=status, due=due, age=90 * DAY)
    vault.add("captures/closed.md", status=status)
    assert vault.rules() == {"captures/closed.md": "quick_note"}


@pytest.mark.parametrize("kind", ["project", "task", "obligation"])
@pytest.mark.parametrize("status", [None, "active", "someday"])
def test_open_work_is_overdue_from_the_day_after(
    vault: Vault, kind: str, status: str | None
) -> None:
    """Every kind of work with a date, before its lead days or its next step are looked at."""
    extra = {} if status is None else {"status": status}
    vault.add("notes/a.md", type=kind, due="2026-12-22", lead_days=5, **extra)
    assert vault.rules() == {"notes/a.md": "overdue"}


@pytest.mark.parametrize("kind", ["note", "idea", "asset", "area"])
def test_other_types_have_no_due_rules(vault: Vault, kind: str) -> None:
    """Only projects, tasks and obligations are overdue or due soon."""
    vault.add("notes/late.md", type=kind, due="2026-12-01")
    vault.add("notes/soon.md", type=kind, due="2026-12-24")
    assert vault.rules() == {}


@pytest.mark.parametrize(
    ("due", "lead", "expected"),
    [
        ("2027-01-02", 14, True),
        ("2027-01-02", 10, True),
        ("2027-01-02", 9, False),
        ("2026-12-23", None, True),
        ("2026-12-24", None, False),
    ],
)
def test_an_obligation_counts_from_its_lead_days(
    vault: Vault, due: str, lead: int | None, expected: bool
) -> None:
    """The day ``due`` minus ``lead_days`` is the first that counts; missing means 0."""
    extra = {} if lead is None else {"lead_days": lead}
    vault.add("obligations/a.md", type="obligation", due=due, **extra)
    assert vault.rules() == ({"obligations/a.md": "obligation"} if expected else {})


def test_a_project_needs_a_next_step_only_while_active(vault: Vault) -> None:
    """A someday project, one without a status and one with a step are left alone."""
    vault.add("projects/active.md", type="project", status="active")
    vault.add("projects/step.md", type="project", status="active", next_action="Call the plumber")
    vault.add("projects/someday.md", type="project", status="someday", age=90 * DAY)
    vault.add("projects/plain.md", type="project", age=90 * DAY)
    vault.add("tasks/active.md", type="task", status="active", age=90 * DAY)
    assert vault.rules() == {"projects/active.md": "no_next_step"}


@pytest.mark.parametrize(("age", "expected"), [(21 * DAY, True), (21 * DAY - 1, False)])
def test_a_project_is_quiet_after_21_days(vault: Vault, age: float, expected: bool) -> None:
    """One second less doesn't count."""
    vault.add("projects/a.md", type="project", status="active", next_action="Call", age=age)
    found = vault.find()
    assert [one.detail for one in found] == (["no change for 21 days"] if expected else [])


@pytest.mark.parametrize(
    ("due", "expected"),
    [("2026-12-23", True), ("2026-12-26", True), ("2026-12-27", False)],
)
@pytest.mark.parametrize("kind", ["project", "task"])
def test_due_soon_is_today_to_three_days(vault: Vault, kind: str, due: str, expected: bool) -> None:
    """The fourth day is too far."""
    vault.add("notes/a.md", type=kind, due=due)
    assert vault.rules() == ({"notes/a.md": "due_soon"} if expected else {})


def test_a_capture_is_only_a_quick_note(vault: Vault) -> None:
    """Its date and its words don't count until it is filed."""
    vault.add("captures/a.md", "The roof has a leak.", type="task", due="2026-12-01")
    assert vault.rules(["roof leak"]) == {"captures/a.md": "quick_note"}


def test_drafts_skipped_notes_and_the_watch_list_never_count(vault: Vault) -> None:
    """Neither by a rule nor by a watched word."""
    for rel in ("drafts/a.md", "notes/skipped.md", "notes/Atlas-Watch.md", "notes/kept.md"):
        vault.add(rel, "The roof has a leak.", type="task", due="2026-12-01")
        vault.add(rel.replace(".md", "-2.md"), "The roof has a leak.")
    skip = {"notes/skipped.md", "notes/skipped-2.md", "notes/Atlas-Watch-2.md"}
    found = vault.find(["roof leak"], skip)
    assert [one.rel for one in found] == ["notes/kept.md", "notes/kept-2.md"]


def test_the_watch_list_itself_is_never_a_match(vault: Vault) -> None:
    """It holds every watched word, so it would always match."""
    vault.add("notes/ATLAS-watch.md", "- roof leak: tell me")
    assert vault.rules(["roof leak"]) == {}


def test_watch_needs_every_word_and_a_recent_change(vault: Vault) -> None:
    """A match counts for seven days after the note changed."""
    vault.add("notes/both.md", "A leak in the roof.", age=0)
    vault.add("notes/one.md", "The roof is fine.", age=0)
    vault.add("notes/week.md", "The roof leak again.", age=7 * DAY)
    vault.add("notes/old.md", "An old roof leak.", age=7 * DAY + 1)
    assert vault.rules(["roof leak"]) == {"notes/both.md": "watch", "notes/week.md": "watch"}


def test_watch_takes_the_first_entry_and_only_untaken_notes(vault: Vault) -> None:
    """A note another rule took keeps that rule."""
    vault.add("notes/a.md", "A roof leak and a boiler.")
    vault.add("tasks/b.md", "A roof leak.", type="task", due="2026-12-01")
    found = vault.find(["boiler", "roof leak"])
    assert [(one.rel, one.detail) for one in found] == [
        ("tasks/b.md", "was due 2026-12-01"),
        ("notes/a.md", "on your watch list: boiler"),
    ]


@pytest.mark.parametrize("words", ['" OR 1', "'; DROP TABLE notes; --", "NEAR(", "*", "?"])
def test_odd_words_are_only_words(vault: Vault, words: str) -> None:
    """Search syntax in the watch list does nothing."""
    vault.add("notes/a.md", "A roof leak.")
    assert vault.rules([words]) == {}
    assert vault.rules([words, "roof"]) == {"notes/a.md": "watch"}


def test_watch_terms_reads_only_the_list() -> None:
    """Front matter, headings, plain and indented lines and empty entries are left out."""
    text = """---
type: note
tags:
- front
---
# Watch
Things to look for:
- roof leak: tell me: at once
  - indented
-no space
- passport
-\x20
- : x
"""
    assert watch_terms(text) == ["roof leak", "passport"]
    assert watch_terms("- boiler:\r\n- gas bill\r\n") == ["boiler", "gas bill"]
    assert watch_terms("") == []


def test_watch_terms_keeps_the_first_twenty() -> None:
    """Blank entries don't use up a place."""
    lines = ["- "] + [f"- word{n}" for n in range(25)]
    assert watch_terms("\n".join(lines)) == [f"word{n}" for n in range(20)]


def test_an_unreadable_watch_note_gives_nothing() -> None:
    """Front matter that never closes would otherwise be read as entries."""
    assert watch_terms("---\ntags:\n- front\n- roof leak") == []
