"""The idea chat asks nothing twice, and its prompts carry the rules a real run showed were needed."""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.jobs.idea_chat import DATA_RULES, PLACE_RULES, QUESTION_PROMPT
from aiplatform.jobs.idea_sessions import FRAME_PROMPT, REVISE_PROMPT, IdeaSessions

ASKED = "1. Who is it for?\n2. How often?"
FRAME = "PROBLEM: Dry.\nASSUMPTION: Daily. | TEST: Look.\nRECOMMENDATION: Build a page."
Made = tuple[IdeaSessions, list[list[dict[str, str]]]]


@pytest.fixture
def make(tmp_path: Path) -> Callable[..., Made]:
    """Sessions whose planner gives the replies in order, and what it was sent."""

    def build(*replies: str) -> Made:
        left, sent = list(replies), []

        def ask(messages: list[dict[str, str]]) -> str:
            sent.append(messages)
            return left.pop(0)

        now = datetime(2026, 1, 2, tzinfo=UTC)
        return (
            IdeaSessions(tmp_path, ask, lambda n, _t: n, lambda _i, _t: "sent", lambda: now),
            sent,
        )

    return build


def test_only_new_questions_are_shown(make: Callable[..., Made]) -> None:
    """A question asked before is left out, whatever its number, case or punctuation."""
    sessions, _ = make(ASKED, "1. HOW often\n2. What colour?")
    made = sessions.answer(sessions.start("Water").id, "Me")
    assert made.state == "asking"
    assert made.turns[-1].text == "1. What colour?"


PATTERN = "What is the exact file name pattern or extension for these"


@pytest.mark.parametrize(
    ("before", "after", "state"),
    [
        (f"{PATTERN} logs?", f"{PATTERN} log files?", "framed"),
        ("Do you want to add plants?", "Do you want to add books?", "asking"),
        ("Show plants due today?", "Show plants due soon?", "asking"),
    ],
)
def test_a_reworded_question_is_a_repeat(
    make: Callable[..., Made], before: str, after: str, state: str
) -> None:
    """Nearly the same words are the same question; one word that matters makes a new one."""
    sessions, _ = make(f"1. {before}", f"1. {after}", FRAME)
    assert sessions.answer(sessions.start("Water").id, "Me").state == state


def test_a_round_with_nothing_new_is_framed(make: Callable[..., Made]) -> None:
    """The same round again ends the questions; the plan is written with the last answer."""
    sessions, sent = make(ASKED, ASKED, FRAME)
    made = sessions.answer(sessions.start("Water").id, "Only the fern")
    assert made.state == "framed"
    assert [turn.role for turn in made.turns] == ["planner", "owner"]
    assert sent[-1][0]["content"] == FRAME_PROMPT
    assert "Only the fern" in sent[-1][1]["content"]
    assert sessions.get(made.id) == made


def test_the_owners_own_words_dont_count_as_asked(make: Callable[..., Made]) -> None:
    """A question the Owner wrote back is still the planner's to ask."""
    sessions, _ = make(ASKED, "1. What colour?")
    made = sessions.answer(sessions.start("Water").id, "What colour?")
    assert made.state == "asking"


@pytest.mark.parametrize("prompt", [QUESTION_PROMPT, FRAME_PROMPT, REVISE_PROMPT])
def test_every_prompt_has_the_shared_rules(prompt: str) -> None:
    """Where it runs, what waits for the Owner, and what the conversation can't change."""
    assert PLACE_RULES in prompt and DATA_RULES in prompt
    assert "approved it: never plan it to happen by itself" in PLACE_RULES


@pytest.mark.parametrize("prompt", [FRAME_PROMPT, REVISE_PROMPT])
def test_a_plan_says_what_happens_after_approval(prompt: str) -> None:
    """A plan that deletes must say so, and that it waits; one real plan left the deleting out."""
    assert "it is done only after the Owner approves what is shown" in prompt
