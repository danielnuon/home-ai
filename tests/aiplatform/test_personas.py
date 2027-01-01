"""Persona files and their enforced grants (spec v2 §6, decision 251)."""

from __future__ import annotations

import contextlib
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.inference.families import Family
from aiplatform.personas import (
    OWN_RULES,
    QUALITY_RULES,
    PersonaError,
    identity_for,
    load,
    parse,
    split,
)
from aiplatform.tool_server.identity import PROFILES, DataClass
from aiplatform.tool_server.policy_engine import PolicyEngine, Verdict
from tests.aiplatform.isolation_world import template_policy

GOOD = """---
id: home-admin
name: Home admin assistant
profile: P16
class_max: internal
grants: [records.read, mail.draft, calendar.list]
model_family: WRITE
context_cap: 32768
burst: false
---
You help with household admin.
"""


def _with(old: str, new: str) -> str:
    assert old in GOOD
    return GOOD.replace(old, new)


def test_good_persona_parses() -> None:
    """Every field lands, typed."""
    p = parse(GOOD)
    assert p.id == "home-admin"
    assert p.profile == "P16"
    assert p.class_max is DataClass.INTERNAL
    assert p.grants == frozenset({"records.read", "mail.draft", "calendar.list"})
    assert p.model_family is Family.WRITE
    assert p.context_cap == 32768
    assert p.burst is False
    assert p.prompt == f"You help with household admin.\n\n{QUALITY_RULES}"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            _with(
                "grants: [records.read, mail.draft, calendar.list]",
                "grants: [records.read, exec.run]",
            ),
            "outside",
        ),
        (_with("profile: P16", "profile: P99"), "unknown profile"),
        (_with("class_max: internal", "class_max: secret"), "class_max"),
        (_with("model_family: WRITE", "model_family: GPT"), "model_family"),
        (_with("burst: false", "burst: yes"), "burst"),
        (_with("context_cap: 32768", "context_cap: 999999"), "context_cap"),
        (_with("context_cap: 32768", "context_cap: 32k"), "context_cap"),
        (_with("id: home-admin", "id: Home Admin"), "id must"),
        (_with("burst: false", "burst: false\nburst: true"), "repeats"),
        (_with("burst: false", "tools: [exec.run]"), "unknown keys"),
        (_with("name: Home admin assistant\n", ""), "missing keys"),
        (_with("grants: [records.read, mail.draft, calendar.list]", "grants: []"), "non-empty"),
        (
            _with("grants: [records.read, mail.draft, calendar.list]", "grants: records.read"),
            "list",
        ),
        (
            _with("grants: [records.read, mail.draft, calendar.list]", "grants: [records.read"),
            "close",
        ),
        (_with("name: Home admin assistant", "name: &anchor x"), "YAML"),
        (_with("You help with household admin.\n", ""), "empty"),
        (GOOD.replace("---\n", "", 1), "start with"),
        ("---\nid: x\n", "closing"),
        ("x" * 70_000, "too large"),
    ],
)
def test_bad_personas_are_refused(text: str, message: str) -> None:
    """Malformed, unknown or too-wide front matter is refused with a reason."""
    with pytest.raises(PersonaError, match=message):
        parse(text)


def test_restricted_persona_may_not_burst() -> None:
    """A persona that may read restricted data can never send work out."""
    text = _with("class_max: internal", "class_max: restricted").replace(
        "burst: false", "burst: true"
    )
    with pytest.raises(PersonaError, match="may not burst"):
        parse(text)


def test_file_name_must_match_id(tmp_path: Path) -> None:
    """personas/<id>.md holds persona <id>."""
    (tmp_path / "home-admin.md").write_text(GOOD)
    assert load(tmp_path / "home-admin.md").id == "home-admin"
    (tmp_path / "other.md").write_text(GOOD)
    with pytest.raises(PersonaError, match="holds persona"):
        load(tmp_path / "other.md")


def test_identity_carries_exactly_the_grant() -> None:
    """The job identity's tool list is the persona's grant and its clearance is class_max."""
    who = identity_for(
        parse(GOOD), agent="job-1", workspace="/tmp/w", workspace_class=DataClass.PUBLIC, task="t1"
    )
    assert who.tools == frozenset({"records.read", "mail.draft", "calendar.list"})
    assert who.clearance is DataClass.INTERNAL
    assert who.profile == "P16"


def test_job_above_class_max_is_refused() -> None:
    """A job in a restricted workspace cannot run an internal-only persona."""
    with pytest.raises(PersonaError, match="may read up to internal"):
        identity_for(
            parse(GOOD), agent="j", workspace="/w", workspace_class=DataClass.RESTRICTED, task="t"
        )


def test_policy_engine_enforces_the_grant() -> None:
    """A tool in the profile but outside the persona's grant is denied by the tool server."""
    assert "web.research" in PROFILES["P16"].tools
    who = identity_for(
        parse(GOOD), agent="j", workspace="/w", workspace_class=DataClass.INTERNAL, task="t"
    )
    engine = PolicyEngine(template_policy())
    denied = engine.decide(who, "web.research", {"query": "x"})
    assert denied.verdict is Verdict.DENY
    assert "own tool list" in denied.reason
    assert "own tool list" not in engine.decide(who, "records.read", {}).reason


@settings(max_examples=300, deadline=None)
@given(st.text(max_size=400))
def test_parse_never_crashes_on_junk(text: str) -> None:
    """Any text either parses or raises PersonaError, nothing else."""
    with contextlib.suppress(PersonaError):
        parse(text)


@settings(max_examples=200, deadline=None)
@given(
    st.lists(
        st.sampled_from(sorted(set().union(*(p.tools for p in PROFILES.values())))),
        min_size=1,
        max_size=6,
    )
)
def test_a_persona_never_gets_a_tool_its_profile_lacks(grants: list[str]) -> None:
    """For any grant list, a parsed persona's grants are inside its profile."""
    text = _with(
        "grants: [records.read, mail.draft, calendar.list]", f"grants: [{', '.join(grants)}]"
    )
    try:
        p = parse(text)
    except PersonaError:
        assert not set(grants) <= PROFILES["P16"].tools
    else:
        assert p.grants <= PROFILES["P16"].tools


def test_split_keeps_body_and_ignores_comments() -> None:
    """Comment lines in front matter are skipped and the body is kept as written."""
    values, body = split("---\n# note\nid: a1\n---\nline one\nline two\n")
    assert values == {"id": "a1"}
    assert body == "line one\nline two"


PERSONAS = Path(__file__).resolve().parents[2] / "personas"


def test_every_shipped_persona_loads() -> None:
    """Every persona file in personas/ parses, matches its file name and stays in its profile."""
    files = sorted(f for f in PERSONAS.glob("*.md") if f.name != "README.md")
    assert len(files) == 63
    personas = [load(f) for f in files]
    assert len({p.id for p in personas}) == len(personas)
    for p in personas:
        assert p.grants <= PROFILES[p.profile].tools
        assert not p.burst
        assert p.prompt.count(QUALITY_RULES) == (p.id != "po-1-atlas")
        assert (OWN_RULES in p.prompt.splitlines()) == (p.id == "po-1-atlas")
        if p.profile == "P17":
            assert p.class_max is DataClass.RESTRICTED


READ_OR_ASK = frozenset(
    {
        "calendar.freebusy", "calendar.list", "contacts.read", "cost.status",
        "directory.profile", "directory.search", "gate.request", "knowledge.search",
        "notes.draft", "notes.list", "notes.read", "notes.search", "notify.owner",
        "pipeline.request_gate", "pipeline.status", "platform.describe", "platform.status",
        "records.history", "records.read", "work.propose_resolution", "work.status",
        "web.lookup", "calc.run", "chats.search",
    }
)  # fmt: skip
"""What Atlas may hold: tools that read, ask or tell, and drafts (decision 265)."""


def test_atlas_holds_no_tool_that_changes_something() -> None:
    """Every change Atlas makes needs the Owner's approval (spec v2 section 15)."""
    root = Path(__file__).resolve().parents[2]
    atlas = parse((root / "personas" / "po-1-atlas.md").read_text())
    assert set(atlas.grants) <= READ_OR_ASK


def test_the_code_reviewer_gives_its_verdict_last() -> None:
    """Asked for a verdict without a place for it, the model gave one before it had worked it out."""
    root = Path(__file__).resolve().parents[2]
    body = split((root / "personas" / "qa-3-redline.md").read_text())[1]
    assert "last line, exactly `Verdict: merge` or `Verdict: do not merge`" in body
