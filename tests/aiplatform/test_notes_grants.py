"""Verify notes.* tools are granted to personal-assistant profiles (P01, P16, P17)."""

from __future__ import annotations

from pathlib import Path

from aiplatform.personas import load
from aiplatform.policy import load_policy
from aiplatform.tool_server.identity import PROFILES
from aiplatform.tool_server.vault_tools import TOOLS

NOTES_TOOLS = frozenset(TOOLS)  # ("notes.read", "notes.list", "notes.search", "notes.draft")
PERSONAL_PROFILES = {"P01", "P16", "P17"}
POLICY_PATH = Path(__file__).resolve().parents[2] / "config" / "policy.yaml"
PERSONAS_DIR = Path(__file__).resolve().parents[2] / "personas"


def test_vault_tools_in_personal_profiles() -> None:
    """Every name in vault_tools.TOOLS is in P01, P16 and P17 tools."""
    for profile_id in PERSONAL_PROFILES:
        profile = PROFILES[profile_id]
        for tool in NOTES_TOOLS:
            assert tool in profile.tools, f"{tool} missing from {profile_id}.tools"


def test_no_other_profile_has_notes_tools() -> None:
    """No other profile has any notes.* tool."""
    for profile_id, profile in PROFILES.items():
        if profile_id in PERSONAL_PROFILES:
            continue
        for tool in NOTES_TOOLS:
            assert tool not in profile.tools, f"{tool} unexpectedly in {profile_id}.tools"


def test_policy_ceiling_has_notes_tools() -> None:
    """config/policy.yaml loaded with load_policy has all four in its tools."""
    policy = load_policy(POLICY_PATH)
    for tool in NOTES_TOOLS:
        assert tool in policy.tools, f"{tool} missing from policy ceiling tools"


def test_personas_grant_notes_tools() -> None:
    """Every persona in P01/P16/P17 grants all four; no other persona grants any notes.* tool."""
    files = sorted(f for f in PERSONAS_DIR.glob("*.md") if f.name != "README.md")
    for persona_file in files:
        persona = load(persona_file)
        if persona.profile in PERSONAL_PROFILES:
            for tool in NOTES_TOOLS:
                assert tool in persona.grants, (
                    f"{tool} missing from {persona_file.name} (profile {persona.profile})"
                )
        else:
            for tool in NOTES_TOOLS:
                assert tool not in persona.grants, (
                    f"{tool} unexpectedly in {persona_file.name} (profile {persona.profile})"
                )
