"""Who may use the calculator and the search of past chats, and what is logged (decision 274)."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from aiplatform import personas
from aiplatform.pipeline_engine.lead_files import AFTER_FILES
from aiplatform.pipeline_engine.lead_web import AFTER_LOOKUP
from aiplatform.tool_server.identity import PROFILES, DataClass, Identity
from aiplatform.tool_server.server import ToolServer
from tests.aiplatform.conftest import RecordingAudit
from tests.aiplatform.isolation_world import template_policy

NEW = {"calc.run", "chats.search"}


def atlas() -> Identity:
    """Atlas with exactly the grants of its persona file."""
    persona = personas.load(personas.REPO_DIR / "po-1-atlas.md")
    return personas.identity_for(
        persona,
        agent="Atlas",
        workspace=str(Path("/made-up")),
        workspace_class=DataClass.INTERNAL,
        task="t",
    )


def test_only_atlas_may_search_past_chats() -> None:
    """Every other profile is without it, so another lead can't read what was said to Atlas."""
    assert [code for code, p in PROFILES.items() if "chats.search" in p.tools] == ["P01"]


@pytest.mark.parametrize("tool", sorted(NEW))
def test_a_tool_is_not_offered_until_it_is_built(tool: str) -> None:
    """The model is never told about a tool that nothing carries out."""
    server = ToolServer(policy=template_policy(), audit=RecordingAudit())
    assert tool not in server.tools_for(atlas())

    server.handlers[tool] = lambda _who, _args: {"done": True}
    assert tool in server.tools_for(atlas())
    assert tool not in server.tools_for(replace(atlas(), tools=frozenset({"work.status"})))


@pytest.mark.parametrize("tool", sorted(NEW))
@pytest.mark.parametrize("granted", [True, False])
def test_the_audit_log_never_holds_what_was_asked(tool: str, granted: bool) -> None:
    """The words and amounts are the Owner's, also when the call is refused."""
    audit = RecordingAudit()
    server = ToolServer(policy=template_policy(), audit=audit)
    answer: dict[str, Any] = {"done": True}
    server.handlers[tool] = lambda _who, _args: answer
    who = atlas() if granted else replace(atlas(), tools=frozenset({"work.status"}))

    result = server.call(who, tool, {"words": "zebrafish", "sum": "4711 * 2"})

    assert result["status"] == ("ok" if granted else "denied")
    assert audit.events[-1]["args_masked"] == {}
    assert "zebrafish" not in repr(audit.events)
    assert "4711" not in repr(audit.events)


def test_both_only_look_so_they_stay_after_outside_text() -> None:
    """A page or a file can't use them to change or send anything."""
    assert set(AFTER_LOOKUP) >= NEW
    assert set(AFTER_FILES) >= NEW
