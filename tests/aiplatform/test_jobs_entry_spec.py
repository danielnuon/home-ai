"""Tests for aiplatform.jobs.__main__.parse_spec with valid front matter and edge cases."""

import pytest

from aiplatform.jobs.__main__ import parse_spec


def _make_spec(
    front: str = "",
    body: str = "",
) -> str:
    """Build a spec string from front matter and body sections."""
    parts = []
    if front:
        parts.append("---")
        parts.append(front)
        parts.append("---")
    parts.append(body)
    return "\n".join(parts)


# --- Valid front matter with a title ---


def test_parse_spec_valid_front_matter_with_title():
    """Parse a spec with complete front matter and a title."""
    text = _make_spec(
        "id: jr1t\njob: code\npersona: dev\ndata_class: public\ntitle: Build the roof",
        "## Instructions\n\nDo the work.\n\n## Inputs\n\n- internal:projects/roof.md",
    )
    spec = parse_spec(text)
    assert spec.id == "jr1t"
    assert spec.kind == "code"
    assert spec.persona == "dev"
    assert spec.cls == "public"
    assert spec.title == "Build the roof"
    assert spec.instructions == "Do the work."
    assert spec.inputs == (("internal", "projects/roof.md"),)


# --- Missing title falls back to id ---


def test_parse_spec_title_falls_back_to_id():
    """When title is absent, title equals id."""
    text = _make_spec(
        "id: jr1t\njob: code\npersona: dev\ndata_class: public",
        "## Instructions\n\nDo the work.",
    )
    spec = parse_spec(text)
    assert spec.title == "jr1t"


# --- Quoted values ---


def test_parse_spec_quoted_values():
    """Front matter values may be quoted; quotes are stripped."""
    text = _make_spec(
        'id: "jr1t"\njob: "code"\npersona: "dev"\ndata_class: "public"\ntitle: "Build the roof"',
        "## Instructions\n\nDo the work.",
    )
    spec = parse_spec(text)
    assert spec.id == "jr1t"
    assert spec.kind == "code"
    assert spec.persona == "dev"
    assert spec.cls == "public"
    assert spec.title == "Build the roof"


# --- Blank lines in front matter ---


def test_parse_spec_blank_lines_in_front_matter():
    """Blank lines inside front matter are tolerated."""
    text = _make_spec(
        "id: jr1t\n\njob: code\n\npersona: dev\ndata_class: public",
        "## Instructions\n\nDo the work.",
    )
    spec = parse_spec(text)
    assert spec.id == "jr1t"
    assert spec.kind == "code"
    assert spec.persona == "dev"
    assert spec.cls == "public"


# --- Instructions heading ends at next level-two heading ---


def test_parse_spec_instructions_stops_at_next_heading():
    """Instructions text stops at the next ## heading."""
    text = _make_spec(
        "id: jr1t\njob: code\npersona: dev\ndata_class: public",
        "## Instructions\n\nDo the work.\n\n## Inputs\n\n- internal:projects/roof.md",
    )
    spec = parse_spec(text)
    assert spec.instructions == "Do the work."


# --- Exact JobSpec fields and input order ---


def test_parse_spec_exact_fields_and_input_order():
    """Inputs appear in the order listed in the spec."""
    text = _make_spec(
        "id: jr1t\njob: code\npersona: dev\ndata_class: public",
        "## Instructions\n\nDo the work.\n\n## Inputs\n\n"
        "- public:docs/readme.md\n- internal:projects/roof.md\n- public:docs/spec.md",
    )
    spec = parse_spec(text)
    assert spec.inputs == (
        ("public", "docs/readme.md"),
        ("internal", "projects/roof.md"),
        ("public", "docs/spec.md"),
    )


# --- Ignored non-list lines in Inputs ---


def test_parse_spec_ignored_non_list_lines_in_inputs():
    """Non-list lines under ## Inputs are ignored."""
    text = _make_spec(
        "id: jr1t\njob: code\npersona: dev\ndata_class: public",
        "## Instructions\n\nDo the work.\n\n## Inputs\n\n"
        "Some note here.\n- internal:projects/roof.md\n"
        "Another note.\n- public:docs/readme.md",
    )
    spec = parse_spec(text)
    assert spec.inputs == (
        ("internal", "projects/roof.md"),
        ("public", "docs/readme.md"),
    )


# --- Restricted references: authorization belongs to fetch_inputs ---


def test_parse_spec_restricted_authorization():
    """A restricted input with class 'restricted' is accepted in inputs."""
    text = _make_spec(
        "id: jr1t\njob: code\npersona: dev\ndata_class: public",
        "## Instructions\n\nDo the work.\n\n## Inputs\n\n- restricted:authorization",
    )
    spec = parse_spec(text)
    assert spec.inputs == (("restricted", "authorization"),)


# --- Parametrized ValueError: absent front matter ---


@pytest.mark.parametrize(
    "text",
    [
        "no front matter at all",
        "---\nno front matter at all",
        "no front matter at all\n---",
    ],
    ids=["no-dashes", "open-dash", "close-dash"],
)
def test_parse_spec_value_error_no_front_matter(text):
    """Absent front matter raises ValueError."""
    with pytest.raises(ValueError):
        parse_spec(text)


# --- Parametrized ValueError: missing required keys ---


@pytest.mark.parametrize(
    "front",
    [
        "id: jr1t\njob: code\npersona: dev",
        "id: jr1t\njob: code\ndata_class: public",
        "id: jr1t\npersona: dev\ndata_class: public",
        "job: code\npersona: dev\ndata_class: public",
    ],
    ids=["missing-data_class", "missing-persona", "missing-job", "missing-id"],
)
def test_parse_spec_value_error_missing_required_key(front):
    """Missing a required front matter key raises ValueError."""
    text = _make_spec(front, "## Instructions\n\nDo the work.")
    with pytest.raises(ValueError):
        parse_spec(text)


# --- Parametrized ValueError: empty required keys ---


@pytest.mark.parametrize(
    "front",
    [
        "id: \njob: code\npersona: dev\ndata_class: public",
        "id: jr1t\njob: \npersona: dev\ndata_class: public",
        "id: jr1t\njob: code\npersona: \ndata_class: public",
        "id: jr1t\njob: code\npersona: dev\ndata_class: ",
    ],
    ids=["empty-id", "empty-job", "empty-persona", "empty-data_class"],
)
def test_parse_spec_value_error_empty_required_key(front):
    """An empty required front matter key raises ValueError."""
    text = _make_spec(front, "## Instructions\n\nDo the work.")
    with pytest.raises(ValueError):
        parse_spec(text)


# --- Parametrized ValueError: empty instructions ---


@pytest.mark.parametrize(
    "body",
    [
        "## Instructions\n\n",
        "## Instructions\n",
        "## Instructions\n\n  \n",
    ],
    ids=["empty-after-heading", "heading-only", "whitespace-only"],
)
def test_parse_spec_value_error_empty_instructions(body):
    """Empty or whitespace-only instructions raise ValueError."""
    text = _make_spec(
        "id: jr1t\njob: code\npersona: dev\ndata_class: public",
        body,
    )
    with pytest.raises(ValueError):
        parse_spec(text)


# --- Parametrized ValueError: unknown input class ---


@pytest.mark.parametrize(
    "body",
    [
        "## Instructions\n\nDo the work.\n\n## Inputs\n\n- unknown:something",
        "## Instructions\n\nDo the work.\n\n## Inputs\n\n- secret:thing",
    ],
    ids=["unknown-class", "secret-class"],
)
def test_parse_spec_value_error_unknown_input_class(body):
    """An input line with an unknown class raises ValueError."""
    text = _make_spec(
        "id: jr1t\njob: code\npersona: dev\ndata_class: public",
        body,
    )
    with pytest.raises(ValueError):
        parse_spec(text)


# --- Parametrized ValueError: empty input rel ---


@pytest.mark.parametrize(
    "body",
    [
        "## Instructions\n\nDo the work.\n\n## Inputs\n\n- public:",
        "## Instructions\n\nDo the work.\n\n## Inputs\n\n- public:  ",
    ],
    ids=["empty-rel", "whitespace-rel"],
)
def test_parse_spec_value_error_empty_input_rel(body):
    """An input line with an empty rel raises ValueError."""
    text = _make_spec(
        "id: jr1t\njob: code\npersona: dev\ndata_class: public",
        body,
    )
    with pytest.raises(ValueError):
        parse_spec(text)
