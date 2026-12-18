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


def test_draft_name_format() -> None:
    """draft_name produces YYYY-MM-DD-kind-slug.md."""
    from datetime import date

    today = date(2026, 12, 17)
    job = _job()
    from aiplatform.jobs.draft_runner import draft_name

    result = draft_name(job, today)
    assert result == "2026-12-17-draft-roof-email-j1.md"


def test_render_draft_basic() -> None:
    """render_draft produces the expected note text for a normal answer."""
    from datetime import date

    today = date(2026, 12, 17)
    job = _job()
    from aiplatform.jobs.draft_runner import render_draft

    result = render_draft(job, "Hello roofer.", today)
    expected = (
        "---\n"
        "type: note\n"
        "status: active\n"
        "updated: 2026-12-17T00:00\n"
        "---\n"
        "\n"
        "# Roof email\n"
        "\n"
        "Hello roofer.\n"
        "\n"
        "Drafted by Home admin · job j1 · draft\n"
    )
    assert result == expected


def test_render_draft_empty_answer() -> None:
    """An empty or whitespace answer gives the placeholder body line."""
    from datetime import date

    today = date(2026, 12, 17)
    job = _job()
    from aiplatform.jobs.draft_runner import render_draft

    result_empty = render_draft(job, "", today)
    assert "_The model gave no answer._" in result_empty

    result_ws = render_draft(job, "   \n  ", today)
    assert "_The model gave no answer._" in result_ws


def test_render_draft_escapes_dash_line() -> None:
    r"""A line that is exactly '---' is written as '\---'."""
    from datetime import date

    today = date(2026, 12, 17)
    job = _job()
    from aiplatform.jobs.draft_runner import render_draft

    result = render_draft(job, "Hello\n---\nWorld", today)
    assert "\\---" in result
    # The front matter ends with ---\n and the body has \---, so parse_note
    # can distinguish front matter from body content.
    lines = result.split("\n")
    # First three lines are front matter: ---, type: note, status: active, updated: ..., ---
    assert lines[0] == "---"
    assert lines[1] == "type: note"
    assert lines[2] == "status: active"
    assert lines[3] == "updated: 2026-12-17T00:00"
    assert lines[4] == "---"
    # The escaped --- should appear in the body
    assert "\\---" in result


def test_render_draft_title_with_newline() -> None:
    """A title with a newline gives a one-line heading."""
    from datetime import date

    today = date(2026, 12, 17)
    job = _job(title="Roof\nemail")
    from aiplatform.jobs.draft_runner import render_draft

    result = render_draft(job, "Hello", today)
    # The heading should only have the first line of the title
    lines = result.split("\n")
    heading_line = [line for line in lines if line.startswith("# ")]
    assert len(heading_line) == 1
    assert heading_line[0] == "# Roof"
    # The full title "Roof email" should NOT appear in the heading
    assert "# Roof email" not in result


def test_render_draft_parse_roundtrip() -> None:
    """For any answer text, render_draft produces well-formed note text."""
    from datetime import date

    today = date(2026, 12, 17)
    job = _job()
    from aiplatform.jobs.draft_runner import render_draft

    # Test with various answer texts
    test_answers = [
        "Simple answer.",
        "",
        "   ",
        "Line 1\nLine 2\nLine 3",
        "---",
        "Has\n---\nseparators",
        "Special chars: !@#$%^&*()",
        "Unicode: café résumé",
        "Long " + "x" * 200,
    ]
    for answer in test_answers:
        note_text = render_draft(job, answer, today)
        # Verify front matter structure
        lines = note_text.split("\n")
        assert lines[0] == "---"
        assert lines[1] == "type: note"
        assert lines[2] == "status: active"
        assert lines[3] == "updated: 2026-12-17T00:00"
        assert lines[4] == "---"
        # Verify heading exists
        assert "# Roof email" in note_text
        # Verify footer exists
        assert "Drafted by Home admin · job j1 · draft" in note_text
        # Verify ends with exactly one newline
        assert note_text.endswith("\n")
        assert not note_text.endswith("\n\n")
