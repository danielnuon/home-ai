"""Coding-CLI configs generated from policy, and the start-up check (spec v2 section 4.6).

A coding CLI (mini-swe-agent today, OpenCode if it wins the bake-off) lives only in the sandbox
image. Its config, meaning model endpoint, MCP servers, permissions, plugins and skills, is not
trusted from the image: the runner generates it here at job start, records its digest, and
refuses to start when the config baked into the image differs. The only MCP server is the tool
server; plugins and skills are always empty; the container never has network or host installs.
"""

import hashlib
import hmac
import json
from collections.abc import Iterable

CLIS = ("mini-swe-agent", "opencode")
TOOL_SERVER = "tool-server"
"""The only MCP server any agent sees (v2 4.6)."""
FORMAT = 1


class ConfigMismatchError(ValueError):
    """The CLI config in the image is not the one generated from policy: the job must not start."""


def generate(cli: str, *, model_endpoint: str, model: str, grants: Iterable[str]) -> str:
    """The config text for ``cli``: canonical JSON (sorted keys, no spaces, one final newline).

    Args:
        cli: One of :data:`CLIS`.
        model_endpoint: The local model's URL as the container sees it (the worker shim).
        model: The model name the CLI asks for.
        grants: The persona's tool-server tool names.

    Returns:
        The config text.

    Raises:
        ValueError: ``cli`` is unknown, or the endpoint or model is empty.
    """
    if cli not in CLIS:
        raise ValueError(f"unknown CLI {cli!r}")
    if not model_endpoint or not model:
        raise ValueError("model endpoint and model are required")
    config = {
        "format": FORMAT,
        "cli": cli,
        "model": {"endpoint": model_endpoint, "name": model},
        "mcp": {TOOL_SERVER: {"grants": sorted(set(grants))}},
        "permissions": {"network": False, "host_install": False, "listen": False},
        "plugins": [],
        "skills": [],
    }
    return json.dumps(config, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"


def digest(text: str) -> str:
    """SHA-256 of ``text`` (UTF-8), hex.

    Args:
        text: A config text.

    Returns:
        The hex digest.
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check(found: str, expected: str) -> str:
    """Refuse a config that differs from the generated one; return its digest when equal.

    Args:
        found: The config text read from the image.
        expected: The text :func:`generate` gave for this job.

    Returns:
        The digest to record with the job.

    Raises:
        ConfigMismatchError: The two differ in any byte.
    """
    found_digest, expected_digest = digest(found), digest(expected)
    if not hmac.compare_digest(found_digest, expected_digest):
        raise ConfigMismatchError(
            f"CLI config {found_digest[:12]} differs from the generated {expected_digest[:12]}; "
            "the job does not start"
        )
    return expected_digest
