"""Property tests for job spec parsing and input validation (Spec v2 §9)."""

from unittest.mock import MagicMock

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.jobs import __main__ as cli
from aiplatform.tool_server.identity import DataClass

# Generator for id and persona: first lowercase letter/digit,
# then optional lowercase ASCII letters, digits and hyphens, max 20 chars.
_id_strategy = st.builds(
    lambda first, tail: first + tail,
    first=st.sampled_from("abcdefghijklmnopqrstuvwxyz0123456789"),
    tail=st.text(
        alphabet="abcdefghijklmnopqrstuvwxyz0123456789-",
        max_size=19,
    ),
)

# Valid instruction strategy: 1-3 words of Unicode letter/number chars,
# joined by single spaces, no outer spaces, no line separators.
_word_strategy = st.text(
    min_size=1,
    max_size=120,
    alphabet=st.characters(blacklist_categories=("Z", "Cc")),
)
_instruction_strategy = st.lists(_word_strategy, min_size=1, max_size=3).map(
    " ".join,
)


def _build_spec(
    id_val: str,
    persona_val: str,
    instructions: str,
    inputs_lines: str = "",
) -> str:
    """Build a valid --- delimited frontmatter spec."""
    frontmatter = (
        f"---\n"
        f"id: {id_val}\n"
        f"persona: {persona_val}\n"
        f"job: draft\n"
        f"data_class: internal\n"
        f"---\n"
        f"\n"
        f"## Instructions\n"
        f"{instructions}\n"
    )
    if inputs_lines:
        frontmatter += f"\n## Inputs\n{inputs_lines}\n"
    return frontmatter


@given(
    id_val=_id_strategy,
    persona_val=_id_strategy,
    instructions=_instruction_strategy,
)
@settings(max_examples=75, derandomize=True, deadline=None)
def test_parse_spec_valid(
    id_val: str,
    persona_val: str,
    instructions: str,
) -> None:
    """Assert parse_spec returns the exact fields and instructions for valid cases."""
    spec_text = _build_spec(id_val, persona_val, instructions)
    result = cli.parse_spec(spec_text)
    assert result.id == id_val
    assert result.kind == "draft"
    assert result.persona == persona_val
    assert result.cls == "internal"
    assert result.title == id_val
    assert result.instructions == instructions
    assert result.inputs == ()


@given(
    id_val=_id_strategy,
    persona_val=_id_strategy,
    instructions=_instruction_strategy,
    duplicate_key=st.sampled_from(["id", "persona", "job", "data_class"]),
    duplicate_value=_id_strategy,
)
@settings(max_examples=75, derandomize=True, deadline=None)
def test_parse_spec_duplicate_key(
    id_val: str,
    persona_val: str,
    instructions: str,
    duplicate_key: str,
    duplicate_value: str,
) -> None:
    """Expect ValueError when one of the four required keys is duplicated."""
    frontmatter_lines = [
        f"id: {id_val}",
        f"persona: {persona_val}",
        "job: draft",
        "data_class: internal",
    ]
    # Insert a duplicate line for the chosen key
    frontmatter_lines.append(f"{duplicate_key}: {duplicate_value}")
    frontmatter = "---\n" + "\n".join(frontmatter_lines)
    frontmatter += "\n---\n\n## Instructions\n" + instructions + "\n"
    with pytest.raises(ValueError):
        cli.parse_spec(frontmatter)


@given(
    note_names=st.lists(
        _id_strategy.map(lambda n: f"notes/{n}.md"),
        min_size=0,
        max_size=5,
        unique=True,
    ),
    restricted_name=_id_strategy.map(lambda n: f"notes/{n}.md"),
    insertion_pos=st.integers(min_value=0, max_value=5),
)
@settings(max_examples=75, derandomize=True, deadline=None)
def test_fetch_inputs_restricted_refused(
    note_names: list[str],
    restricted_name: str,
    insertion_pos: int,
) -> None:
    """Require ValueError and zero client.read calls even for a late invalid class."""
    # Build inputs: some valid internal notes, then a restricted input
    inputs_lines = ""
    for name in note_names:
        inputs_lines += f"- internal:{name}\n"
    # Insert the restricted input at a generated position
    parts = []
    for i, name in enumerate(note_names):
        parts.append(f"- internal:{name}\n")
        if i == insertion_pos:
            parts.append(f"- restricted:{restricted_name}\n")
    if insertion_pos >= len(note_names):
        parts.append(f"- restricted:{restricted_name}\n")
    inputs_lines = "".join(parts)

    spec_text = _build_spec("test-id", "test-persona", "Do something", inputs_lines)
    result = cli.parse_spec(spec_text)

    client = MagicMock()
    with pytest.raises(ValueError):
        cli.fetch_inputs(client, DataClass.INTERNAL, result.inputs)
    client.read.assert_not_called()


def test_parse_spec_single_carriage_return() -> None:
    """A body consisting of a single carriage return must raise ValueError."""
    spec_text = _build_spec("test-id", "test-persona", "\r")
    with pytest.raises(ValueError):
        cli.parse_spec(spec_text)


def test_parse_spec_spaces_and_tabs() -> None:
    """A body consisting of spaces and tabs must raise ValueError."""
    spec_text = _build_spec("test-id", "test-persona", " \t \t ")
    with pytest.raises(ValueError):
        cli.parse_spec(spec_text)


def test_parse_spec_zero_followed_by_cr() -> None:
    """A 0 followed by carriage return gives instructions equal to '0'."""
    spec_text = _build_spec("test-id", "test-persona", "0\r")
    result = cli.parse_spec(spec_text)
    assert result.instructions == "0"
