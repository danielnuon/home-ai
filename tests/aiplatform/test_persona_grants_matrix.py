"""Test class ceilings and exact grants across the shipped personas (spec v2 §6).

Loads every personas/*.md, builds an identity for each, and asserts that the
PolicyEngine enforces the persona's grant ceiling even when the profile
contains tools the persona itself omitted.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from aiplatform.personas import Persona, PersonaError, identity_for, load
from aiplatform.tool_server.identity import PROFILES, DataClass
from aiplatform.tool_server.policy_engine import ASK_GATE, PolicyEngine, Verdict
from tests.aiplatform.isolation_world import template_policy

PERSONAS = Path(__file__).resolve().parents[2] / "personas"

FS_TOOLS = frozenset({"fs.read", "fs.list", "fs.search", "fs.write", "fs.patch"})
EXEC_WEB = frozenset({"exec.run", "web.research", "browser.task"})


def _safe_tools(grants: frozenset[str]) -> list[str]:
    """Return grants that the engine can decide with empty args."""
    return sorted(
        t for t in grants if t not in FS_TOOLS and t not in EXEC_WEB and t not in ASK_GATE
    )


def _load_all() -> list[tuple[Path, Persona]]:
    """Return (path, persona) for every shipped persona file."""
    files = sorted(f for f in PERSONAS.glob("*.md") if f.name != "README.md")
    return [(f, load(f)) for f in files]


class TestIdentityForClassCeiling:
    """identity_for must refuse workspace_class above persona.class_max."""

    def test_above_class_max_raises(self) -> None:
        """A workspace_class above the persona's class_max raises PersonaError."""
        for _path, persona in _load_all():
            if persona.class_max is DataClass.PUBLIC:
                with pytest.raises(PersonaError, match="may read up to public"):
                    identity_for(
                        persona,
                        agent="test",
                        workspace="/tmp/w",
                        workspace_class=DataClass.INTERNAL,
                        task="t",
                    )
            elif persona.class_max is DataClass.INTERNAL:
                with pytest.raises(PersonaError, match="may read up to internal"):
                    identity_for(
                        persona,
                        agent="test",
                        workspace="/tmp/w",
                        workspace_class=DataClass.RESTRICTED,
                        task="t",
                    )

    def test_permitted_class_succeeds(self) -> None:
        """A workspace_class at or below class_max succeeds."""
        for _path, persona in _load_all():
            who = identity_for(
                persona,
                agent="test",
                workspace="/tmp/w",
                workspace_class=persona.class_max,
                task="t",
            )
            assert who.clearance is persona.class_max
            assert who.tools == persona.grants


class TestPolicyEngineEnforcesGrants:
    """PolicyEngine must deny tools the persona omitted, even if the profile allows them."""

    def test_omitted_tool_denied(self) -> None:
        """A tool in the profile but not in the persona's grants is denied."""
        for _path, persona in _load_all():
            profile_tools = PROFILES[persona.profile].tools
            omitted = sorted(profile_tools - persona.grants)
            if not omitted:
                continue
            who = identity_for(
                persona,
                agent="test",
                workspace="/tmp/w",
                workspace_class=persona.class_max,
                task="t",
            )
            engine = PolicyEngine(template_policy())
            for tool in omitted:
                decision = engine.decide(who, tool, {})
                assert decision.verdict is Verdict.DENY, (
                    f"{persona.id} ({persona.profile}): {tool} should be denied"
                )

    def test_granted_tool_allowed(self) -> None:
        """A tool in the persona's grants is allowed by the engine."""
        for _path, persona in _load_all():
            safe = _safe_tools(persona.grants)
            if not safe:
                continue
            who = identity_for(
                persona,
                agent="test",
                workspace="/tmp/w",
                workspace_class=persona.class_max,
                task="t",
            )
            engine = PolicyEngine(template_policy())
            decision = engine.decide(who, safe[0], {})
            assert decision.verdict is Verdict.ALLOW, f"{persona.id}: {safe[0]} should be allowed"


class TestIdentityFieldsMatchParsedPersona:
    """The Identity's tools and clearance must match the persona's parsed fields."""

    def test_tools_match_grants(self) -> None:
        """Identity.tools equals the persona's grants for every persona."""
        for _path, persona in _load_all():
            who = identity_for(
                persona,
                agent="test",
                workspace="/tmp/w",
                workspace_class=persona.class_max,
                task="t",
            )
            assert who.tools == persona.grants

    def test_clearance_matches_class_max(self) -> None:
        """Identity.clearance equals the persona's class_max for every persona."""
        for _path, persona in _load_all():
            who = identity_for(
                persona,
                agent="test",
                workspace="/tmp/w",
                workspace_class=persona.class_max,
                task="t",
            )
            assert who.clearance is persona.class_max

    def test_profile_matches(self) -> None:
        """Identity.profile equals the persona's profile for every persona."""
        for _path, persona in _load_all():
            who = identity_for(
                persona,
                agent="test",
                workspace="/tmp/w",
                workspace_class=persona.class_max,
                task="t",
            )
            assert who.profile == persona.profile


class TestConcreteOmittedToolRefusal:
    """Verify at least one persona has an omitted tool that is concretely refused."""

    def test_at_least_one_persona_has_omitted_tool(self) -> None:
        """At least one persona omits a tool that its profile allows."""
        found = False
        for _path, persona in _load_all():
            profile_tools = PROFILES[persona.profile].tools
            omitted = profile_tools - persona.grants
            if omitted:
                found = True
                break
        assert found, "Every persona must grant all profile tools (vacuous pass)"

    def test_concrete_refusal(self) -> None:
        """Pick a persona with omitted tools and assert the engine denies one."""
        for _path, persona in _load_all():
            profile_tools = PROFILES[persona.profile].tools
            omitted = sorted(profile_tools - persona.grants)
            if not omitted:
                continue
            who = identity_for(
                persona,
                agent="test",
                workspace="/tmp/w",
                workspace_class=persona.class_max,
                task="t",
            )
            engine = PolicyEngine(template_policy())
            decision = engine.decide(who, omitted[0], {})
            assert decision.verdict is Verdict.DENY, f"{persona.id}: {omitted[0]} should be denied"
            break


class TestNoWidening:
    """Assert no widening: persona grants are always a subset of profile tools."""

    def test_grants_subset_of_profile(self) -> None:
        """Every persona's grants are a subset of its profile's tools."""
        for _path, persona in _load_all():
            assert persona.grants <= PROFILES[persona.profile].tools

    def test_identity_tools_subset_of_profile(self) -> None:
        """The identity's tool list is a subset of the profile's tools."""
        for _path, persona in _load_all():
            who = identity_for(
                persona,
                agent="test",
                workspace="/tmp/w",
                workspace_class=persona.class_max,
                task="t",
            )
            assert who.tools <= PROFILES[persona.profile].tools


class TestTemporaryPersonaFile:
    """Create a temporary persona file and verify identity_for works."""

    def test_temp_persona_loads_and_identities(self, tmp_path: Path) -> None:
        """A temporary persona file loads and produces a valid identity."""
        content = """---
id: test-temp
name: Test Temp
profile: P16
class_max: internal
grants: [records.read, mail.draft]
model_family: WRITE
burst: false
---
A test persona.
"""
        path = tmp_path / "test-temp.md"
        path.write_text(content)

        try:
            persona = load(path)
            assert persona.id == "test-temp"
            assert persona.grants == frozenset({"records.read", "mail.draft"})
            who = identity_for(
                persona,
                agent="test",
                workspace="/tmp/w",
                workspace_class=DataClass.INTERNAL,
                task="t",
            )
            assert who.tools == persona.grants
            assert who.clearance is DataClass.INTERNAL
        finally:
            path.unlink()
