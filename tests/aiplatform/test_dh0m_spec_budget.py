"""The prompt budget of a spec: where it starts, and what it leaves alone."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import spec_check

LIMIT = 78_640
"""Characters: the last whole token below 60 percent of 32,768 tokens, at four a token."""


def _spec(length: int, extra: str = "") -> str:
    """A valid spec of exactly ``length`` characters."""
    head = f"---\nid: dh0m\ndata_class: public\n{extra}---\n# Title\n"
    return head + "y" * (length - len(head))


def _budget(text: str) -> list[str]:
    """The problems that name the prompt budget."""
    return [p for p in spec_check.problems(text, lambda _path: True) if "prompt budget" in p]


@pytest.mark.parametrize(("length", "refused"), [(LIMIT, 0), (LIMIT + 1, 1)])
def test_the_limit_is_sixty_percent_of_the_context(length: int, refused: int) -> None:
    """The longest spec that fits passes; one more character is refused."""
    assert len(_budget(_spec(length))) == refused


@pytest.mark.parametrize("job", ["plan", "draft", "summarize"])
def test_only_code_jobs_have_the_budget(job: str) -> None:
    """Other jobs send no tool output after the text, so they keep their own limits."""
    assert _budget(_spec(LIMIT + 1, f"job: {job}\n")) == []


def test_named_reads_are_not_charged() -> None:
    """Many long reads, in any form, never refuse a short spec."""
    reads = "".join(
        f"- `{command}`\n"
        for command in (
            "sed -n 1,900000p scripts/local-coder/task_queue.py",
            "cat scripts/local-coder/task_queue.py",
            "sed -n '/^def main/,$p' scripts/local-coder/task_queue.py",
        )
    )
    assert _budget(_spec(200) + "\n## Read only these\n" + reads * 5) == []


def test_the_agent_still_cuts_long_output() -> None:
    """Reads may go uncharged only while the agent's template cuts what they print."""
    root = Path(__file__).resolve().parents[2]
    template = (root / "scripts/local-coder/agent.yaml").read_text(encoding="utf-8")
    assert "output.output | length <= 4000" in template
    assert "output.output[:2000]" in template
    assert "output.output[-2000:]" in template
