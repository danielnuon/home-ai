"""Property tests for job spec parsing and input validation (Spec v2 §9)."""

from unittest.mock import MagicMock

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.jobs import __main__ as cli
from aiplatform.tool_server.identity import DataClass

# Generator for id and persona: lower ASCII letters and digits,
# with optional internal hyphens, 1..20 chars.
_id_strategy = st.text(
    min_size=1,
    max_size=20,
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789",
).filter(lambda s: s.isalnum() or all(c in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in s))


def _build_spec(id_val: str, persona_val: str, instructions: str, inputs_lines: str = "") -> str:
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
    instructions=st.text(min_size=1, max_size=500),
)
@settings(max_examples=75, derandomize=True, deadline=None)
def test_parse_spec_valid(id_val: str, persona_val: str, instructions: str) -> None:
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
    instructions=st.text(min_size=1, max_size=500),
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
)
@settings(max_examples=75, derandomize=True, deadline=None)
def test_fetch_inputs_restricted_refused(
    note_names: list[str],
    restricted_name: str,
) -> None:
    """Require ValueError and zero client.read calls even for a late invalid class."""
    # Build inputs: some valid internal notes, then a restricted input
    inputs_lines = ""
    for name in note_names:
        inputs_lines += f"- internal:{name}\n"
    # Add a restricted input at the end
    inputs_lines += f"- restricted:{restricted_name}\n"

    spec_text = _build_spec("test-id", "test-persona", "Do something", inputs_lines)
    result = cli.parse_spec(spec_text)

    client = MagicMock()
    with pytest.raises(ValueError):
        cli.fetch_inputs(client, DataClass.INTERNAL, result.inputs)
    client.read.assert_not_called()
