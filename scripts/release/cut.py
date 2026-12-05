"""Cut a release: tag a commit on `main` that passed CI, and publish its notes (decision 228).

Run by `.github/workflows/release.yml` after CI passes on a push to `main`, with the commit
checked out and every tag fetched. It tags only a commit that comes after the newest release
tag, so a slower run for an older commit never gets a higher version, and a re-run for a commit
that already has its tag does nothing. Versions and notes come from `aiplatform.release.version`.

Usage: python3 scripts/release/cut.py --sha SHA --repo OWNER/NAME [--dry-run]
"""

import argparse
import json
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from aiplatform.release.version import (
    display,
    newest,
    next_version,
    pr_numbers,
    release_notes,
)

OWNER_TIME_ZONE = ZoneInfo("America/Los_Angeles")
"""Release dates follow the Owner's calendar, so an evening release is not dated tomorrow."""


def say(text: str) -> None:
    """Print a line to the workflow's log."""
    sys.stdout.write(text + "\n")


def run(*args: str) -> str:
    """Run a command and return its standard output, stripped."""
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout.strip()


def git(*args: str) -> str:
    """Run git in the current directory."""
    return run("git", *args)


def is_ancestor(older: str, newer: str) -> bool:
    """Whether `older` is an ancestor of `newer` (or the same commit)."""
    return subprocess.run(["git", "merge-base", "--is-ancestor", older, newer]).returncode == 0


def main() -> int:
    """Decide, tag and publish; print what happened."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--sha", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    sha = git("rev-parse", "--verify", f"{args.sha}^{{commit}}")
    tags = git("tag", "--list", "v*").split()
    latest = newest(tags)
    if latest:
        tagged = git("rev-parse", f"{latest}^{{commit}}")
        if tagged == sha:
            say(f"{sha[:12]} is already {latest}; nothing to do.")
            return 0
        if not is_ancestor(tagged, sha):
            say(f"{sha[:12]} does not come after {latest}; a newer release exists.")
            return 0
    version = next_version(tags, datetime.now(OWNER_TIME_ZONE).date())
    title = f"Brain {display(version)}"
    if latest:
        subjects = git("log", "--first-parent", "--format=%s", f"{latest}..{sha}").splitlines()
        prs = [
            json.loads(run("gh", "api", f"repos/{args.repo}/pulls/{number}"))
            for number in pr_numbers(subjects)
        ]
        notes = release_notes(prs)
    else:
        notes = "The first versioned release. Later releases list what changed since this one.\n"
    say(f"{title} at {sha[:12]}\n\n{notes}")
    if args.dry_run:
        return 0
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as file:
        file.write(notes)
    # verbatim: by default git drops lines starting with "#", which are the notes' headings.
    git("tag", "-a", "--cleanup=verbatim", version, "-m", title, "-m", notes, sha)
    git("push", "origin", f"refs/tags/{version}")
    run(
        "gh",
        "release",
        "create",
        version,
        "--repo",
        args.repo,
        "--title",
        title,
        "--notes-file",
        file.name,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
