"""Tests for LeadWeb.lookup branch selection (spec v2 section 17.1).

Constructs a turn tree with multiple branches and verifies that lookup
reads Owner texts only from the selected branch.
"""

import sqlite3
from datetime import date
from unittest.mock import Mock

from aiplatform.pipeline_engine.lead_web import TOOL, LeadWeb
from aiplatform.pipeline_engine.store import WorkStore
from aiplatform.tool_server.identity import Identity
from aiplatform.web_lookup.rounds import Found


def _build_store_and_branches() -> tuple[WorkStore, str, dict, dict, str, str, str, str, str]:
    """Build a store with a selected branch, sibling, later turn, and different thread."""
    conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    store = WorkStore(conn)

    thread = store.open_thread("atlas", "test")
    session = store.lead_session(thread, "full", "web")

    # Selected branch: Owner text -> Lead reply -> Owner question
    first = store.add_turn(session, None, "owner", "What is the weather?")
    reply = store.add_turn(
        session,
        first.id,
        "lead",
        "REPLY-SECRET https://example.com/REPLY",
        tool="NOTE-SECRET",
    )
    question = store.add_turn(session, reply.id, "owner", "What about tomorrow?")

    # Sibling Owner branch (sibling to first, NOT on the path)
    sibling = store.add_turn(session, None, "owner", "SECRET-SIBLING")

    # Later Owner turn (child of question, NOT on the path)
    later = store.add_turn(session, question.id, "owner", "SECRET-LATER")

    # Different thread with Owner turn
    thread2 = store.open_thread("atlas", "other")
    session2 = store.lead_session(thread2, "full", "web")
    other = store.add_turn(session2, None, "owner", "SECRET-OTHER")

    return store, thread, session, session2, question.id, sibling, later, other, conn


class TestBranchSelection:
    """Owner texts come only from the selected branch."""

    def test_selected_branch_only(self) -> None:
        """Only Owner turns on the path are collected for lookup."""
        store, thread, _, _, question_id, _, _, _, conn = _build_store_and_branches()

        fake = Mock()
        fake.run.return_value = Found(searched=())

        lead_web = LeadWeb(store, fake, lambda: date(2026, 12, 30))

        who = Identity(
            "atlas",
            "P01",
            "test",
            extra={"thread": thread, "turn": question_id},
        )
        args = {"key": "ARG-SECRET", "url": "https://example.com/ARG"}

        lead_web.lookup(who, args)

        # Exactly one run call
        fake.run.assert_called_once()

        # Captured arguments
        texts = fake.run.call_args[0][0]
        links = fake.run.call_args[0][1]
        today = fake.run.call_args[0][2]

        # texts should be Owner texts from the selected branch only, in order
        assert texts == ("What is the weather?", "What about tomorrow?")

        # empty links
        assert links == ()

        # expected day
        assert today == date(2026, 12, 30)

        # All distinct secrets absent from captured arguments
        secrets = {
            "NOTE-SECRET",
            "REPLY-SECRET",
            "ARG-SECRET",
            "SECRET-SIBLING",
            "SECRET-LATER",
            "SECRET-OTHER",
        }
        all_args = str(fake.run.call_args)
        for secret in secrets:
            assert secret not in all_args

        # handlers mapping contains exactly the web tool
        handlers = lead_web.handlers()
        assert list(handlers.keys()) == [TOOL]

        conn.close()
