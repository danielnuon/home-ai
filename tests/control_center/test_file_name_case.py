"""No two tracked files differ only in capitalisation (the Mac's disk ignores case).

v2026.12.57 failed to install on the Mac because ``Markdown.tsx`` and ``markdown.ts`` sat in one
folder: CI on Linux built it, the Mac's web build could not.
"""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _stems(path: str) -> str:
    """The path as a case-insensitive import sees it: lower case, without the extension."""
    return path.lower().rsplit(".", 1)[0] if path.endswith((".ts", ".tsx")) else path.lower()


def test_no_paths_differ_only_in_case() -> None:
    """Every tracked path, and every TypeScript module name, is unique ignoring case."""
    files = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.split()
    seen: dict[str, str] = {}
    clashes = []
    for path in files:
        key = _stems(path)
        if key in seen:
            clashes.append((seen[key], path))
        seen[key] = path
    assert clashes == []
