"""Tell from a spec's text whether its task is big, and give a big one more room from the start.

Of 774 first attempts (2026-12-25 to 30), specs that asked for code and tests in more than
:data:`LARGE_CHARS` characters passed 35 times in 56, and the smaller ones 640 in 718. The big ones
mostly ran out of steps or time in code that was nearly right, and a retry that starts over costs
more than the steps that were missing.

Standard library only: the queue imports it.
"""

import re
from collections.abc import Iterable

LARGE_CHARS = 2200
"""A spec's body above this many characters is large, when it asks for code and tests."""

FACTOR = 1.5
"""How many times a large task's first attempt gets the spec's steps and minutes."""


def is_large(spec: str, allowed: Iterable[str]) -> bool:
    """Whether a coding spec is big enough to run out of steps.

    Args:
        spec: The whole spec, with its front matter.
        allowed: Its ``allowed_paths``.

    Returns:
        True for a body over :data:`LARGE_CHARS` that asks for tests and something else. A spec
        that carries its edit ready to run (a heredoc) is long without being hard, so it is not.
    """
    tests = [path.startswith("tests/") for path in allowed]
    body = re.sub(r"\A---\n.*?\n---\n", "", spec, count=1, flags=re.DOTALL)
    ready = re.search(r"<<-?\s*['\"]?\w", body)
    return any(tests) and not all(tests) and len(body) > LARGE_CHARS and not ready


def raised(steps: int, minutes: int) -> tuple[int, int]:
    """The steps and minutes of a large task's first attempt."""
    return round(steps * FACTOR), round(minutes * FACTOR)
