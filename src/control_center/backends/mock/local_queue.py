"""The Local agents page on mock data: a small queue mid-run, for development and tests."""

from datetime import UTC, datetime, timedelta
from typing import Any

from control_center.backends.local_queue import parse_export
from control_center.contract.local_queue import LocalQueueOverview

SPLIT = "prompt outgrew the CODE context; split the spec (R-67)"
TASKS: list[tuple[str, str, str, dict[str, Any]]] = [
    ("wi1-work-item-create", "Create a work item at G0", "done", {"attempts": 1}),
    (
        "wi2-work-item-list",
        "List work items by stage",
        "review",
        {"attempts": 1, "branch": "local/wi2-work-item-list", "note": "3 checks passed"},
    ),
    ("i1-idea-create", "Create an idea with its rubric", "running", {"attempts": 1}),
    (
        "i2-idea-list",
        "List ideas by score",
        "pending",
        {"depends_on": ["i1-idea-create"], "waiting": "waits for i1-idea-create (running)"},
    ),
    ("cf1-conformance-rows", "Conformance rows from the spec", "pending", {}),
    ("p2-finance-ofx", "Parse OFX statements", "blocked", {"attempts": 2, "note": SPLIT}),
    (
        "p1-finance-csv",
        "Parse bank CSV exports",
        "superseded",
        {"attempts": 2, "note": "split into p1a-csv-amount", "replaced_by": ["p1a-csv-amount"]},
    ),
    ("p1a-csv-amount", "Parse one CSV amount", "pending", {}),
]
"""Id, title, state and the fields that differ from a fresh task."""


def _at(now: datetime, minutes: int) -> str:
    return (now - timedelta(minutes=minutes)).isoformat()


def fixture(now: datetime) -> dict[str, Any]:
    """An export as the queue writes it, with a task in most states."""
    tasks = []
    for task_id, title, state, extra in TASKS:
        ran = extra.get("attempts", 0) > 0 and state != "running"
        tasks.append(
            {
                "id": task_id,
                "title": title,
                "state": state,
                "waiting": None,
                "depends_on": [],
                "priority": 40,
                "attempts": 0,
                "max_attempts": 2,
                "minutes": 30,
                "branch": None,
                "replaced_by": [],
                "note": "",
                "created": _at(now, 300),
                "started": _at(now, 6),
                "updated": _at(now, 5),
                "last_attempt": {
                    "ok": state in ("done", "review"),
                    "exit_status": "Submitted" if state in ("done", "review") else None,
                    "steps": 22,
                    "minutes": 3.3,
                    "note": extra.get("note", "3 checks passed"),
                    "time": _at(now, 40),
                }
                if ran
                else None,
            }
            | extra
        )
    counts: dict[str, int] = {}
    for task in tasks:
        counts[task["state"]] = counts.get(task["state"], 0) + 1
    events = [
        ("i1-idea-create", "claimed", "attempt 1", 6),
        ("wi2-work-item-list", "review", "3 checks passed", 40),
        ("p2-finance-ofx", "blocked", SPLIT, 90),
    ]
    top = now.replace(minute=0, second=0, microsecond=0)
    pattern = [(1, 1, 0), (2, 1, 0), (0, 2, 1), (1, 0, 0), (2, 2, 0), (1, 1, 1)]
    activity = [
        {
            "hour": (top - timedelta(hours=23 - i)).isoformat(),
            "started": pattern[i % 6][0],
            "finished": pattern[i % 6][1],
            "failed": pattern[i % 6][2],
        }
        for i in range(24)
    ]
    review = "# Phase 11 review list\n\n## Branches to review\n- local/wi2-work-item-list\n"
    return {
        "version": 1,
        "updated": _at(now, 5),
        "counts": counts,
        "tasks": tasks,
        "events": [
            {"time": _at(now, ago), "id": i, "event": e, "note": n} for i, e, n, ago in events
        ],
        "activity": activity,
        "reviews": [{"name": "REVIEW-phase11", "text": review}],
    }


class MockLocalQueue:
    """The fixture queue, as of now."""

    def overview(self) -> LocalQueueOverview:
        """The fixture, parsed the same way the installed Brain parses the real export."""
        now = datetime.now(UTC)
        return parse_export(fixture(now), now)

    def fingerprint(self) -> str:
        """The fixture never changes."""
        return ""
