"""A job's timeline: one JSON line per agent step, for Brain's Jobs page (decision 257).

``run.py`` appends a line after each step and a closing line with the files the branch changed.
The queue copies the file into Brain's export while the job runs. Prompts are never written: a
step keeps the text the agent wrote before its command (its stated reason), the command, the
exit status and an excerpt of the result. A restricted job writes no excerpt at all.

Standard library only, so the queue and the tests can import it without mini-swe-agent.
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

REASON_CAP = 1000
COMMAND_CAP = 500
EXCERPT_CAP = 2000
FILES_CAP = 200
APPROVALS_CAP = 20
GAP = "\n…\n"


def now() -> str:
    """The time in UTC, to the second."""
    return datetime.datetime.now(datetime.UTC).replace(microsecond=0).isoformat()


def cap(text: Any, limit: int) -> str:
    """``text`` as a string of at most ``limit`` characters, cut at the end."""
    value = text if isinstance(text, str) else "" if text is None else str(text)
    return value[:limit]


def excerpt(text: Any, limit: int = EXCERPT_CAP) -> str:
    """Head and tail of ``text`` within ``limit`` characters, the middle marked as cut."""
    value = cap(text, 10**9)
    if len(value) <= limit:
        return value
    keep = limit - len(GAP)
    head = keep // 2
    return value[:head] + GAP + value[len(value) - (keep - head) :]


def stated_reason(message: dict[str, Any]) -> str:
    """The agent's words for a step: its reply text, else the end of its thinking.

    Qwen on the MLX server often answers with a tool call and no text; its reasoning then arrives
    as ``reasoning_content``. The end of the reasoning is where it settles on what to do, so that
    part is kept when it runs past :data:`REASON_CAP`.
    """
    content = message.get("content")
    if isinstance(content, str) and content.strip():
        return content.strip()
    thinking = message.get("reasoning_content")
    if not isinstance(thinking, str) or not thinking.strip():
        return ""
    thinking = thinking.strip()
    return thinking if len(thinking) <= REASON_CAP else "…" + thinking[-(REASON_CAP - 1) :]


def step_line(  # noqa: PLR0913 one step's fields
    step: int,
    reason: Any,
    actions: list[dict[str, Any]],
    outputs: list[dict[str, Any]],
    *,
    excerpts: bool,
    tokens_per_second: float | None = None,
) -> dict[str, Any]:
    """One step: its stated reason, and each command with its exit status and result excerpt.

    ``approvals`` stays empty for sandboxed jobs; it is in the shape now for gated jobs later.
    """
    commands = []
    for index, action in enumerate(actions):
        output = outputs[index] if index < len(outputs) else {}
        code = output.get("returncode")
        commands.append(
            {
                "command": cap(action.get("command"), COMMAND_CAP),
                "exit": code if isinstance(code, int) and not isinstance(code, bool) else None,
                "excerpt": excerpt(output.get("output")) if excerpts else None,
            }
        )
    result: dict[str, Any] = {
        "step": step,
        "time": now(),
        "reason": cap(reason, REASON_CAP),
        "commands": commands,
        "approvals": [],
    }
    if tokens_per_second is not None:
        result["tokens_per_second"] = tokens_per_second
    return result


def start_line(model: Any, step_limit: int, route: str = "local") -> dict[str, Any]:
    """The opening line: where the job runs, on which model, and its step limit."""
    return {
        "start": True,
        "time": now(),
        "route": route,
        "model": cap(model, 120),
        "step_limit": step_limit,
    }


def numstat_files(numstat: str) -> list[dict[str, Any]]:
    """``git diff --numstat`` as files with lines added and removed (None for binary files)."""
    files = []
    for line in numstat.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        added, removed, name = parts
        files.append(
            {
                "path": cap(name, 300),
                "added": int(added) if added.isdigit() else None,
                "removed": int(removed) if removed.isdigit() else None,
            }
        )
    return files[:FILES_CAP]


def final_line(step: int, exit_status: Any, files: list[dict[str, Any]]) -> dict[str, Any]:
    """The closing line: how the run ended and the files its branch changed."""
    return {
        "step": step,
        "time": now(),
        "final": True,
        "exit_status": cap(exit_status, 64) or None,
        "files": files[:FILES_CAP],
    }


class Timeline:
    """Appends lines to a job's ``timeline.jsonl``; a write error never stops the run."""

    def __init__(self, path: Path | None, *, excerpts: bool = True) -> None:
        """Write to ``path`` (nothing when None); ``excerpts`` False for a restricted job."""
        self.path = path
        self.excerpts = excerpts
        if path is not None:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                self.path = None

    def write(self, line: dict[str, Any]) -> None:
        """Append one line, flushed so the queue sees it at once."""
        if self.path is None:
            return
        try:
            with self.path.open("a", encoding="utf-8") as out:
                out.write(json.dumps(line, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def start(self, model: Any, step_limit: int, route: str = "local") -> None:
        """Record where and on what the job runs."""
        self.write(start_line(model, step_limit, route))

    def step(
        self,
        step: int,
        reason: Any,
        actions: list[dict[str, Any]],
        outputs: list[dict[str, Any]],
        *,
        tokens_per_second: float | None = None,
    ) -> None:
        """Record one step."""
        self.write(
            step_line(
                step,
                reason,
                actions,
                outputs,
                excerpts=self.excerpts,
                tokens_per_second=tokens_per_second,
            )
        )

    def final(self, step: int, exit_status: Any, numstat: str) -> None:
        """Record how the run ended and what its branch changed."""
        self.write(final_line(step, exit_status, numstat_files(numstat)))


def read(path: Path, limit_bytes: int = 4_000_000) -> list[dict[str, Any]]:
    """The lines of a timeline that parse as objects, from at most the last ``limit_bytes``."""
    try:
        with path.open("rb") as src:
            size = src.seek(0, 2)
            src.seek(max(0, size - limit_bytes))
            raw = src.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    lines = raw.splitlines()
    if len(raw.encode()) >= limit_bytes and lines:
        lines = lines[1:]  # the first line may be cut
    out = []
    for line in lines:
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            out.append(value)
    return out
