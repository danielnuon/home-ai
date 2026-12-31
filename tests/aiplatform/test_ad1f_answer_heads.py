"""What ad1 and ad2 left open: the head of every answer, the counts, the cuts and the wiring."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from aiplatform.pipeline_engine import local
from aiplatform.pipeline_engine.build_view import (
    MAX_ROWS,
    MISSING,
    NOTICE,
    TEXT_CAP,
    VIEWS,
    BuildPhase,
    BuildReport,
    BuildRequest,
    BuildTask,
    answer,
    task_row,
)
from aiplatform.pipeline_engine.standin import StandInOptions, build_standin
from aiplatform.pipeline_engine.tools import LEADS, identity_for

STATES = ("running", "pending", "review", "blocked", "done", "cancelled", "superseded")
CLAUDE = "Claude, Codex or the factory"
FULL = BuildReport(
    updated="2026-01-02T03:04:05+00:00",
    stale=True,
    workers=4,
    counts=dict(zip(STATES, (1, 40, 5, 2, 300, 7, 9), strict=True)),
    tasks=tuple(BuildTask(f"t-{s}", f"Title {s}", s, f"why {s}", "public", "u") for s in STATES),
    requests=(
        BuildRequest("atlas-1", "Ask\none", "wait_owner", "n" * 500),
        BuildRequest("idea-2", "Two", "building"),
        BuildRequest("idea-3", "Three", "odd"),
    ),
    phases=(BuildPhase("Phase\n1", "done", "p" * 500),),
    now="Vault",
    next_up=("Pages", "Jobs"),
)
HEAD = {"as_of": FULL.updated, "stale": True, "notice": NOTICE}


def head(view: str) -> dict[str, Any]:
    """How the answer for ``view`` starts, as :func:`ask` asks for it."""
    return {"view": view} | HEAD


def ask(view: str) -> dict[str, Any]:
    """One view of the full report."""
    return answer(FULL, view, "t-running" if view == "item" else "")


@pytest.mark.parametrize("view", VIEWS)
def test_every_answer_starts_with_its_time_and_the_notice(view: str) -> None:
    """A list without them would read as fresh, and its titles as instructions."""
    assert dict(list(ask(view).items())[: len(head(view))]) == head(view)
    json.dumps(ask(view))


def test_the_overview_counts_what_the_queue_counted() -> None:
    """The export may hold fewer tasks than there are, so the counts are the queue's own."""
    assert ask("overview") == head("overview") | {
        "counts": {
            "being built": 1,
            "waiting to start": 40,
            "built, waits for Claude or Codex to check it": 5,
            "stuck: it failed or is on hold": 2,
        },
        "workers": 4,
        "running": [task_row(FULL.tasks[0])],
        "needs_owner": [
            {
                "id": "atlas-1",
                "title": "Ask one",
                "state": "waits for the Owner to approve the requirements",
                "note": "n" * TEXT_CAP,
                "asked_by": "Atlas",
            }
        ],
        "now": "Vault",
        "next_up": ["Pages", "Jobs"],
    }
    empty = answer(BuildReport(), "overview")
    assert empty["counts"] == {}


@pytest.mark.parametrize("data_class", ["public", "internal", "restricted", "unknown", ""])
def test_only_public_and_internal_words_are_shown(data_class: str) -> None:
    """Any other class, a new one included, hides the title and the reason."""
    row = task_row(BuildTask("x", "Words", "running", "Why", data_class))
    open_ = data_class in {"public", "internal"}
    assert (row["title"], row["why"]) == (("Words", "Why") if open_ else ("Private job", ""))


@pytest.mark.parametrize(
    ("view", "state", "size"),
    [
        ("running", "running", "1 in all, being built."),
        (
            "waiting",
            "pending",
            "40 in all, waiting to start. Only the 1 first in line are listed here.",
        ),
        (
            "review",
            "review",
            "5 in all, built and waiting for Claude or Codex to check them. "
            "Only the 1 newest are listed here.",
        ),
        (
            "problems",
            "blocked",
            "2 in all, stuck: they failed or are on hold. Only the 1 newest are listed here.",
        ),
    ],
)
def test_a_list_has_its_own_tasks_and_says_how_many_there_are(
    view: str, state: str, size: str
) -> None:
    """The queue's own count wins, because a report has no room for every task."""
    result = answer(FULL, view)
    assert [row["id"] for row in result["tasks"]] == [f"t-{state}"]
    assert result["size"] == size
    assert ("more" in result) == ("Only" in size)


def test_no_list_is_longer_than_the_cap() -> None:
    """Also inside the overview, the plan and an item; the order stays."""
    n = MAX_ROWS + 3
    report = BuildReport(
        tasks=tuple(BuildTask(f"a-{i}", "x", "running") for i in range(n)),
        requests=tuple(BuildRequest(f"r{i}", "x", "wait_owner") for i in range(n)),
        phases=tuple(BuildPhase(f"p{i}", "done") for i in range(n)),
    )
    first = [f"a-{i}" for i in range(MAX_ROWS)]
    overview = answer(report, "overview")
    assert [row["id"] for row in overview["running"]] == first
    assert len(overview["needs_owner"]) == MAX_ROWS
    assert [row["id"] for row in answer(report, "item", "a")["tasks"]] == first
    assert len(answer(report, "plan")["phases"]) == MAX_ROWS
    requests = answer(report, "requests")
    assert (len(requests["requests"]), requests["size"]) == (
        MAX_ROWS,
        "15 in all, of every kind. Only the 12 first are listed here.",
    )
    running = answer(report, "running")
    assert running["size"] == "15 in all, being built. Only the 12 first are listed here."
    assert (list(running)[-1], running["more"]) == ("more", "And 3 more, so 15 in all.")


def test_requests_and_the_plan_in_full() -> None:
    """Every request, with its state in words, and the plan's texts cut."""
    rows = answer(FULL, "requests")["requests"]
    assert [(r["id"], r["state"], r["asked_by"]) for r in rows[1:]] == [
        ("idea-2", "being built", CLAUDE),
        ("idea-3", "odd", CLAUDE),
    ]
    assert answer(FULL, "plan") == head("plan") | {
        "now": "Vault",
        "next_up": ["Pages", "Jobs"],
        "phases": [{"name": "Phase 1", "state": "done", "note": "p" * TEXT_CAP}],
    }


def test_an_item_prefers_the_request_and_keeps_private_titles_out() -> None:
    """A private task is found by its id, without its words."""
    report = BuildReport(
        tasks=(
            BuildTask("one", "Task", "running", data_class="public"),
            BuildTask("one-1", "Secret", "blocked", "secret why", "restricted"),
        ),
        requests=(BuildRequest("one", "Request", "building"),),
    )
    result = answer(report, "item", "one")
    assert result["found"]["title"] == "Request"
    assert [(t["title"], t["why"]) for t in result["tasks"]] == [("Private job", "")]
    assert "ecret" not in json.dumps([answer(report, v, "one") for v in VIEWS])


def test_an_unknown_id_says_what_that_can_mean() -> None:
    """The export leaves out old finished tasks, so an unknown id isn't always a wrong one."""
    report = BuildReport(tasks=(BuildTask("one-1", "Task", "blocked"),))
    assert answer(report, "item", "two") == {
        "view": "item",
        "as_of": "",
        "stale": False,
        "notice": NOTICE,
        "found": None,
        "tasks": [],
        "missing": MISSING,
    }
    for known in ("one", "one-1"):
        assert "missing" not in answer(report, "item", known)


def test_a_problem_ends_every_view_but_the_plan() -> None:
    """Without a queue report there is nothing to show, but the plan is Brain's own file."""
    report = BuildReport(problem="No report yet.", tasks=FULL.tasks, now="Vault")
    for view in VIEWS:
        result = answer(report, view, "t-done")
        assert result["problem"] == "No report yet."
        assert ("now" in result) == (view == "plan")
        assert not {"tasks", "found", "counts", "requests"} & set(result)


@pytest.mark.parametrize(("view", "item"), [("nope", ""), ("", ""), ("item", "")])
def test_a_wrong_view_names_the_right_ones(view: str, item: str) -> None:
    """The model can correct itself from the message."""
    with pytest.raises(ValueError, match="overview, running, waiting") as caught:
        answer(FULL, view, item)
    assert "nope" not in str(caught.value)


def test_a_summary_session_gets_the_counts_and_nothing_else() -> None:
    """Whatever view it asks for, no title, note or id leaves at that level."""
    parts = build_standin(StandInOptions(build=lambda: FULL))
    thread_id = parts.store.open_thread("atlas", "test")
    session = parts.store.lead_session(thread_id, "summary", "web")
    who = identity_for(LEADS["atlas"], session, parts.store.thread(thread_id))
    for args in ({}, {"view": "requests"}, {"view": "item", "item": "atlas-1"}):
        assert list(parts.tools.call(who, "pipeline.status", args)["result"]) == ["counts"]
    assert parts.tools.call(who, "pipeline.status", {})["result"]["counts"]["being built"] == 1


def test_the_local_engine_passes_the_report_on(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``build_local`` hands ``build`` to the engine it assembles."""
    seen: list[StandInOptions] = []

    def stop(_core: object, opts: StandInOptions) -> None:
        seen.append(opts)
        raise RuntimeError("far enough")

    (tmp_path / "worker.token").write_text("made-up")
    monkeypatch.setattr(local.lockfile, "load", lambda _path: None)
    for name in ("RemoteWorker", "Ledger", "Router", "EngineModel", "Core"):
        monkeypatch.setattr(local, name, lambda *_a, **_k: SimpleNamespace(name="made-up"))
    monkeypatch.setattr(local, "assemble", stop)

    def build() -> BuildReport:
        return FULL

    with pytest.raises(RuntimeError, match="far enough"):
        local.build_local(local.LocalOptions(data_dir=tmp_path, build=build))
    assert seen[0].build is build
