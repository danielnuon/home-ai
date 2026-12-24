"""Tests for vault_extras module."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from unittest.mock import patch

import pytest

from aiplatform.personal.brief import Brief, Group, Item
from aiplatform.personal.vault_extras import (
    EXTRAS_DOWN,
    Extras,
    add_nudges,
    fetch,
    with_renewals,
)
from aiplatform.personal.weekly import WeeklyReview

FAKE_SOCKET = Path("/tmp/fake.sock")


class TestFetch:
    """Tests for the fetch function."""

    def test_fetch_one_nudge_one_renewal(self) -> None:
        """Fetch turns one nudge and one renewal into the two Items."""
        today = dt.date(2025, 1, 15)
        answer = {
            "ok": True,
            "nudges": [
                {
                    "rel": "meeting",
                    "title": "Team standup",
                    "area": "work",
                    "when": "2025-01-16",
                    "cls": "public",
                }
            ],
            "renewals": [
                {
                    "rel": "laptop",
                    "title": "Warranty",
                    "area": "assets",
                    "when": "2025-06-01",
                    "cls": "internal",
                }
            ],
        }
        expected_nudge = Item("Team standup", "2025-01-16", "public/meeting", "work")
        expected_renewal = Item(
            "Warranty warranty ends",
            "2025-06-01",
            "internal/laptop",
            "assets",
        )
        expected = Extras(nudges=(expected_nudge,), renewals=(expected_renewal,))

        with patch("aiplatform.personal.vault_extras.ipc.call") as mock_call:
            mock_call.return_value = answer
            result = fetch(today, socket=FAKE_SOCKET)

        mock_call.assert_called_once_with(
            FAKE_SOCKET,
            {"op": "brief.extras", "today": "2025-01-15"},
            timeout=10.0,
        )
        assert result == expected

    def test_fetch_empty_lists(self) -> None:
        """Empty lists give Extras()."""
        today = dt.date(2025, 1, 15)
        answer = {"ok": True, "nudges": [], "renewals": []}

        with patch("aiplatform.personal.vault_extras.ipc.call") as mock_call:
            mock_call.return_value = answer
            result = fetch(today, socket=FAKE_SOCKET)

        assert result == Extras()

    @pytest.mark.parametrize(
        "answer",
        [
            {"ok": False},
            {"ok": True, "nudges": None, "renewals": []},
            {"ok": True, "nudges": [], "renewals": None},
            {"ok": True, "nudges": "not a list", "renewals": []},
            {"ok": True, "nudges": [], "renewals": "not a list"},
        ],
    )
    def test_fetch_none_on_bad_ok_or_missing_list(self, answer: dict) -> None:
        """Parametrized answers that give None: ok not True, missing list."""
        today = dt.date(2025, 1, 15)

        with patch("aiplatform.personal.vault_extras.ipc.call") as mock_call:
            mock_call.return_value = answer
            result = fetch(today, socket=FAKE_SOCKET)

        assert result is None

    @pytest.mark.parametrize(
        "entry",
        [
            {"rel": "x", "area": "a", "when": "2025-01-01", "cls": "public"},
            {"rel": "x", "title": "t", "when": "2025-01-01", "cls": "public"},
            {"rel": "x", "title": "t", "area": "a", "cls": "public"},
        ],
    )
    def test_fetch_none_on_missing_key(self, entry: dict) -> None:
        """An entry without a required key gives None."""
        today = dt.date(2025, 1, 15)
        answer = {"ok": True, "nudges": [entry], "renewals": []}

        with patch("aiplatform.personal.vault_extras.ipc.call") as mock_call:
            mock_call.return_value = answer
            result = fetch(today, socket=FAKE_SOCKET)

        assert result is None

    def test_fetch_none_on_bad_when(self) -> None:
        """When 'soon' gives None."""
        today = dt.date(2025, 1, 15)
        answer = {
            "ok": True,
            "nudges": [
                {
                    "rel": "x",
                    "title": "t",
                    "area": "a",
                    "when": "soon",
                    "cls": "public",
                }
            ],
            "renewals": [],
        }

        with patch("aiplatform.personal.vault_extras.ipc.call") as mock_call:
            mock_call.return_value = answer
            result = fetch(today, socket=FAKE_SOCKET)

        assert result is None

    def test_fetch_none_on_bad_cls(self) -> None:
        """Cls 'restricted' gives None."""
        today = dt.date(2025, 1, 15)
        answer = {
            "ok": True,
            "nudges": [
                {
                    "rel": "x",
                    "title": "t",
                    "area": "a",
                    "when": "2025-01-01",
                    "cls": "restricted",
                }
            ],
            "renewals": [],
        }

        with patch("aiplatform.personal.vault_extras.ipc.call") as mock_call:
            mock_call.return_value = answer
            result = fetch(today, socket=FAKE_SOCKET)

        assert result is None

    def test_fetch_none_on_area_not_text(self) -> None:
        """Area as int gives None."""
        today = dt.date(2025, 1, 15)
        answer = {
            "ok": True,
            "nudges": [
                {
                    "rel": "x",
                    "title": "t",
                    "area": 7,
                    "when": "2025-01-01",
                    "cls": "public",
                }
            ],
            "renewals": [],
        }

        with patch("aiplatform.personal.vault_extras.ipc.call") as mock_call:
            mock_call.return_value = answer
            result = fetch(today, socket=FAKE_SOCKET)

        assert result is None

    def test_fetch_none_on_short_when(self) -> None:
        """When '20260102' gives None."""
        today = dt.date(2025, 1, 15)
        answer = {
            "ok": True,
            "nudges": [
                {
                    "rel": "x",
                    "title": "t",
                    "area": "a",
                    "when": "20260102",
                    "cls": "public",
                }
            ],
            "renewals": [],
        }

        with patch("aiplatform.personal.vault_extras.ipc.call") as mock_call:
            mock_call.return_value = answer
            result = fetch(today, socket=FAKE_SOCKET)

        assert result is None

    def test_fetch_none_on_one_bad_entry(self) -> None:
        """One bad entry beside a good one gives None."""
        today = dt.date(2025, 1, 15)
        answer = {
            "ok": True,
            "nudges": [
                {
                    "rel": "good",
                    "title": "Good",
                    "area": "a",
                    "when": "2025-01-01",
                    "cls": "public",
                },
                {
                    "rel": "bad",
                    "title": "",
                    "area": "a",
                    "when": "2025-01-01",
                    "cls": "public",
                },
            ],
            "renewals": [],
        }

        with patch("aiplatform.personal.vault_extras.ipc.call") as mock_call:
            mock_call.return_value = answer
            result = fetch(today, socket=FAKE_SOCKET)

        assert result is None

    def test_fetch_none_on_oserror(self) -> None:
        """OSError from the call gives None."""
        today = dt.date(2025, 1, 15)

        with patch("aiplatform.personal.vault_extras.ipc.call") as mock_call:
            mock_call.side_effect = OSError("connection failed")
            result = fetch(today, socket=FAKE_SOCKET)

        assert result is None

    def test_fetch_none_on_valueerror(self) -> None:
        """ValueError from the call gives None."""
        today = dt.date(2025, 1, 15)

        with patch("aiplatform.personal.vault_extras.ipc.call") as mock_call:
            mock_call.side_effect = ValueError("bad response")
            result = fetch(today, socket=FAKE_SOCKET)

        assert result is None


class TestAddNudges:
    """Tests for the add_nudges function."""

    def _make_brief(
        self,
        groups: tuple[Group, ...] = (),
        approvals: tuple[Item, ...] = (),
        away: bool = False,
    ) -> Brief:
        return Brief(
            date="2025-01-15",
            away=away,
            groups=groups,
            approvals=approvals,
        )

    def test_add_nudges_into_existing_owner_group(self) -> None:
        """Into an existing Owner group (its agenda kept, order by when)."""
        brief = self._make_brief(
            groups=(
                Group(
                    "alice",
                    "Alice",
                    agenda=(Item("Agenda item", "2025-01-16", "a", "work"),),
                ),
            )
        )
        extras = Extras(
            nudges=(
                Item("Nudge B", "2025-01-17", "nudge/b", "work"),
                Item("Nudge A", "2025-01-16", "nudge/a", "work"),
            )
        )
        owner = ("alice", "Alice")

        result = add_nudges(brief, extras, owner)

        assert result is not brief
        assert result.away == brief.away
        assert result.date == brief.date
        assert len(result.groups) == 1
        alice_group = result.groups[0]
        assert alice_group.principal == "alice"
        assert alice_group.display_name == "Alice"
        # Agenda kept
        assert alice_group.agenda == brief.groups[0].agenda
        # Nudges sorted by when, then title
        assert len(alice_group.nudges) == 2
        assert alice_group.nudges[0].title == "Nudge A"
        assert alice_group.nudges[0].when == "2025-01-16"
        assert alice_group.nudges[1].title == "Nudge B"
        assert alice_group.nudges[1].when == "2025-01-17"

    def test_add_nudges_into_existing_owner_group_sorts_together(self) -> None:
        """An Owner group with a nudge later than a new one ends in date order."""
        brief = self._make_brief(
            groups=(
                Group(
                    "alice",
                    "Alice",
                    nudges=(Item("Later nudge", "2025-01-20", "nudge/late", "work"),),
                ),
            )
        )
        extras = Extras(nudges=(Item("Earlier nudge", "2025-01-16", "nudge/early", "work"),))
        owner = ("alice", "Alice")

        result = add_nudges(brief, extras, owner)

        assert len(result.groups[0].nudges) == 2
        assert result.groups[0].nudges[0].title == "Earlier nudge"
        assert result.groups[0].nudges[0].when == "2025-01-16"
        assert result.groups[0].nudges[1].title == "Later nudge"
        assert result.groups[0].nudges[1].when == "2025-01-20"

    def test_add_nudges_as_new_first_group(self) -> None:
        """As a new first group."""
        brief = self._make_brief(groups=(Group("bob", "Bob"),))
        extras = Extras(nudges=(Item("Hi", "2025-01-16", "nudge/x", "work"),))
        owner = ("alice", "Alice")

        result = add_nudges(brief, extras, owner)

        assert len(result.groups) == 2
        assert result.groups[0].principal == "alice"
        assert result.groups[0].nudges == (Item("Hi", "2025-01-16", "nudge/x", "work"),)
        assert result.groups[1].principal == "bob"

    def test_add_nudges_unchanged_when_away(self) -> None:
        """Unchanged when away, also with None."""
        brief = self._make_brief(away=True)
        extras = Extras(nudges=(Item("Hi", "2025-01-16", "nudge/x", "work"),))
        owner = ("alice", "Alice")

        result = add_nudges(brief, extras, owner)

        assert result is brief

    def test_add_nudges_unchanged_when_away_with_none(self) -> None:
        """Unchanged when away, also with None."""
        brief = self._make_brief(away=True)
        owner = ("alice", "Alice")

        result = add_nudges(brief, None, owner)

        assert result is brief

    def test_add_nudges_none_adds_one_line(self) -> None:
        """None adds one line."""
        brief = self._make_brief()
        owner = ("alice", "Alice")

        result = add_nudges(brief, None, owner)

        assert len(result.approvals) == 1
        assert result.approvals[0] == EXTRAS_DOWN

    def test_add_nudges_none_no_dup_when_vault_approval_exists(self) -> None:
        """None adds one line, but not when the brief already has an approval with ref vault."""
        brief = self._make_brief(approvals=(Item("Vault approval", None, "vault", ""),))
        owner = ("alice", "Alice")

        result = add_nudges(brief, None, owner)

        assert result is brief
        assert len(result.approvals) == 1

    def test_add_nudges_no_nudges_unchanged(self) -> None:
        """No nudges: unchanged."""
        brief = self._make_brief()
        extras = Extras()
        owner = ("alice", "Alice")

        result = add_nudges(brief, extras, owner)

        assert result is brief


class TestWithRenewals:
    """Tests for the with_renewals function."""

    def test_with_renewals_old_warranty_goes(self) -> None:
        """An old warranty line goes."""
        review = WeeklyReview(
            date="2025-01-12",
            renewals=(Item("Old warranty warranty ends", "2025-01-20", "old", "assets"),),
        )
        extras = Extras(renewals=(Item("New warranty", "2025-01-25", "renewal/x", "assets"),))

        result = with_renewals(review, extras)

        assert result is not review
        assert result.date == review.date
        assert len(result.renewals) == 1
        assert result.renewals[0].title == "New warranty"

    def test_with_renewals_document_line_stays(self) -> None:
        """A document line stays."""
        review = WeeklyReview(
            date="2025-01-12",
            renewals=(Item("Document expiry", "2025-01-20", "doc", "legal"),),
        )
        extras = Extras(renewals=(Item("New warranty", "2025-01-25", "renewal/x", "assets"),))

        result = with_renewals(review, extras)

        assert len(result.renewals) == 2
        titles = [r.title for r in result.renewals]
        assert "Document expiry" in titles
        assert "New warranty" in titles

    def test_with_renewals_vault_in_date_order(self) -> None:
        """The vault's is in, in date order."""
        review = WeeklyReview(
            date="2025-01-12",
            renewals=(
                Item("Doc A", "2025-01-10", "doc", "legal"),
                Item("Doc B", "2025-01-30", "doc", "legal"),
            ),
        )
        extras = Extras(renewals=(Item("Warranty C", "2025-01-20", "renewal/c", "assets"),))

        result = with_renewals(review, extras)

        assert len(result.renewals) == 3
        assert result.renewals[0].title == "Doc A"
        assert result.renewals[0].when == "2025-01-10"
        assert result.renewals[1].title == "Warranty C"
        assert result.renewals[1].when == "2025-01-20"
        assert result.renewals[2].title == "Doc B"
        assert result.renewals[2].when == "2025-01-30"

    def test_with_renewals_none_changes_nothing(self) -> None:
        """None changes nothing."""
        review = WeeklyReview(
            date="2025-01-12",
            renewals=(Item("Doc A", "2025-01-10", "doc", "legal"),),
        )

        result = with_renewals(review, None)

        assert result is review

    def test_with_renewals_old_warranty_ends_removed(self) -> None:
        """Old renewals whose title ends with ' warranty ends' are removed."""
        review = WeeklyReview(
            date="2025-01-12",
            renewals=(
                Item("Old warranty warranty ends", "2025-01-20", "old", "assets"),
                Item("Document date", "2025-01-25", "doc", "legal"),
            ),
        )
        extras = Extras(renewals=(Item("New warranty", "2025-01-30", "renewal/x", "assets"),))

        result = with_renewals(review, extras)

        assert len(result.renewals) == 2
        titles = [r.title for r in result.renewals]
        assert "Old warranty warranty ends" not in titles
        assert "Document date" in titles
        assert "New warranty" in titles


class TestImmutability:
    """Tests that the brief and review passed in are equal to copies made before the call."""

    def test_add_nudges_does_not_mutate_brief(self) -> None:
        """The brief passed in is not mutated."""
        original_nudges = (Item("Nudge", "2025-01-16", "nudge/x", "work"),)
        extras = Extras(nudges=original_nudges)
        brief = Brief(
            date="2025-01-15",
            away=False,
            groups=(Group("alice", "Alice"),),
        )
        owner = ("alice", "Alice")

        add_nudges(brief, extras, owner)

        # The original brief's groups should be unchanged
        assert brief.groups[0].nudges == ()

    def test_add_nudges_does_not_mutate_extras(self) -> None:
        """The extras passed in is not mutated."""
        original_nudges = (Item("Nudge", "2025-01-16", "nudge/x", "work"),)
        extras = Extras(nudges=original_nudges)
        brief = Brief(
            date="2025-01-15",
            away=False,
            groups=(Group("alice", "Alice"),),
        )
        owner = ("alice", "Alice")

        add_nudges(brief, extras, owner)

        assert extras.nudges == original_nudges

    def test_with_renewals_does_not_mutate_review(self) -> None:
        """The review passed in is not mutated."""
        original_renewals = (Item("Doc", "2025-01-10", "doc", "legal"),)
        review = WeeklyReview(
            date="2025-01-12",
            renewals=original_renewals,
        )
        extras = Extras(renewals=(Item("New", "2025-01-20", "renewal/x", "assets"),))

        with_renewals(review, extras)

        assert review.renewals == original_renewals

    def test_with_renewals_does_not_mutate_extras(self) -> None:
        """The extras passed in is not mutated."""
        original_renewals = (Item("New", "2025-01-20", "renewal/x", "assets"),)
        extras = Extras(renewals=original_renewals)
        review = WeeklyReview(
            date="2025-01-12",
            renewals=(Item("Doc", "2025-01-10", "doc", "legal"),),
        )

        with_renewals(review, extras)

        assert extras.renewals == original_renewals
