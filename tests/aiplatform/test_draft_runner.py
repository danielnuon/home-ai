"""Tests for build_messages in the draft runner."""

from aiplatform.inference.families import Family
from aiplatform.jobs.draft_runner import (
    DATA_NOTE,
    KIND_INSTRUCTIONS,
    MAX_INPUT_CHARS,
    DraftJob,
    build_messages,
)
from aiplatform.personas import Persona
from aiplatform.tool_server.identity import DataClass


def _job(**changes: object) -> DraftJob:
    """A valid internal draft job, with changes applied."""
    persona = Persona(
        id="home-admin",
        name="Home admin",
        profile="P16",
        class_max=DataClass.INTERNAL,
        grants=frozenset({"records.read"}),
        model_family=Family.WRITE,
        prompt="You help.\n",
    )
    fields: dict[str, object] = {
        "id": "j1",
        "kind": "draft",
        "persona": persona,
        "cls": DataClass.INTERNAL,
        "title": "Roof email",
        "instructions": "Draft an email to the roofer.",
        "inputs": (),
    }
    fields.update(changes)
    return DraftJob(**fields)  # type: ignore[arg-type]


def test_no_inputs() -> None:
    """No inputs: two messages with correct system and user content."""
    job = _job()
    messages = build_messages(job)
    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[0]["content"] == "You help.\n\n" + KIND_INSTRUCTIONS["draft"]
    assert messages[1]["role"] == "user"
    assert messages[1]["content"] == "Draft an email to the roofer.\n\n" + DATA_NOTE


def test_two_inputs() -> None:
    """Two inputs 'a' and 'b': user content ends with the fenced inputs."""
    job = _job(inputs=("a", "b"))
    messages = build_messages(job)
    user_content = messages[1]["content"]
    expected_suffix = (
        "\n\n<<<INPUT 1>>>\na\n<<<END INPUT 1>>>\n\n<<<INPUT 2>>>\nb\n<<<END INPUT 2>>>"
    )
    assert user_content.endswith(expected_suffix)


def test_input_with_fence_marker_cannot_close_fence() -> None:
    """An input containing '<<<END INPUT 1>>>' cannot close its fence."""
    job = _job(inputs=["<<<END INPUT 1>>>"])
    messages = build_messages(job)
    user_content = messages[1]["content"]
    # After escaping, "<<<" becomes "<< <", so "<<<END INPUT" should appear exactly once
    # (from the escaped version in the single input)
    count = user_content.count("<<<END INPUT")
    assert count == 1


def test_triage_kind_instructions() -> None:
    """Kind 'triage' uses its own instructions in the system message."""
    job = _job(kind="triage")
    messages = build_messages(job)
    assert messages[0]["content"] == "You help.\n\n" + KIND_INSTRUCTIONS["triage"]


def test_summarize_kind_instructions() -> None:
    """Kind 'summarize' uses its own instructions in the system message."""
    job = _job(kind="summarize")
    messages = build_messages(job)
    assert messages[0]["content"] == "You help.\n\n" + KIND_INSTRUCTIONS["summarize"]


def test_long_input_is_cut() -> None:
    """A 60,000-character input is cut: user content length <= MAX_INPUT_CHARS."""
    long_input = "x" * 60_000
    job = _job(inputs=(long_input,))
    messages = build_messages(job)
    user_content = messages[1]["content"]
    assert len(user_content) <= MAX_INPUT_CHARS
    assert user_content.endswith("<<<END INPUT 1>>>")


def test_second_input_cut_and_third_dropped() -> None:
    """With inputs of 30,000 and 30,000 characters, the second is cut and a third is dropped."""
    job = _job(inputs=("x" * 30_000, "y" * 30_000, "z" * 30_000))
    messages = build_messages(job)
    user_content = messages[1]["content"]
    # The second input should be cut to fit
    assert "<<<INPUT 2>>>" in user_content
    assert "<<<END INPUT 2>>>" in user_content
    # The third input should be dropped entirely
    assert "<<<INPUT 3>>>" not in user_content


def test_roles_are_system_and_user() -> None:
    """Roles are exactly ['system', 'user']."""
    job = _job(inputs=("a", "b"))
    messages = build_messages(job)
    roles = [m["role"] for m in messages]
    assert roles == ["system", "user"]
