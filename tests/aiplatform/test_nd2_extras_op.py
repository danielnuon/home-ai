"""``brief.extras``: only the scheduler gets reminders and warranty dates, never private areas (nd2)."""

import json
import os
from datetime import UTC, date, datetime, timedelta

import pytest

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import BRAIN, TOOLS, _note, vault  # noqa: F401

TODAY = date(2026, 12, 18)
TOUCHED = TODAY - timedelta(days=5)
ENDS = TODAY + timedelta(days=10)


def _add(service: VaultService, cls: DataClass, area: str, name: str) -> None:
    """A task that waits on the Owner and an asset whose warranty ends soon."""
    folder = class_dir(service.root, cls) / "notes"
    task = _note("task", area, f"Task {name}", status="active", next_action="Call")
    asset = _note("asset", area, f"Asset {name}") + f"\n- warranty_end: {ENDS}\n"
    when = datetime(TOUCHED.year, TOUCHED.month, TOUCHED.day, 12, tzinfo=UTC).timestamp()
    for kind, text in (("task", task), ("asset", asset)):
        path = folder / f"{kind}-{name}.md"
        path.write_text(text)
        os.utime(path, (when, when))


def _ask(service: VaultService, uid: int = 0, **fields: object) -> dict[str, object]:
    return service.handle(uid, {"op": "brief.extras", "today": TODAY.isoformat()} | fields)


def test_root_gets_both_lists_with_the_class(vault: VaultService) -> None:  # noqa: F811
    """Public comes first; an entry holds the title, place, area, date and class, and no body."""
    vault.brief_uid = 0
    _add(vault, DataClass.INTERNAL, "home-yard", "roof")
    _add(vault, DataClass.PUBLIC, "side-projects", "site")
    vault.refresh()
    seen: list[object] = []
    vault.audit = seen.append

    def entry(kind: str, name: str, area: str, cls: str, when: date) -> dict[str, str]:
        rel, title = f"notes/{kind}-{name}.md", f"{kind.title()} {name}"
        return {"rel": rel, "title": title, "area": area, "when": when.isoformat(), "cls": cls}

    assert _ask(vault) == {
        "ok": True,
        "nudges": [
            entry("task", "site", "side-projects", "public", TOUCHED),
            entry("task", "roof", "home-yard", "internal", TOUCHED),
        ],
        "renewals": [
            entry("asset", "site", "side-projects", "public", ENDS),
            entry("asset", "roof", "home-yard", "internal", ENDS),
        ],
    }
    assert seen == []


def test_restricted_notes_and_areas_never_show(vault: VaultService) -> None:  # noqa: F811
    """Neither a restricted note nor an internal one in a restricted area is in the answer."""
    vault.brief_uid = 0
    _add(vault, DataClass.RESTRICTED, "finances", "bank")
    _add(vault, DataClass.INTERNAL, "health", "doctor")
    vault.refresh()
    assert _ask(vault) == {"ok": True, "nudges": [], "renewals": []}


def test_nobody_else_may_ask(vault: VaultService) -> None:  # noqa: F811
    """Brain, the tool server, the queue's jobs, and root when it has no brief are refused."""
    assert _ask(vault)["error"] == "forbidden"
    vault.brief_uid, vault.jobs_uid = 0, 501
    assert [_ask(vault, uid)["error"] for uid in (BRAIN, TOOLS, 501)] == ["forbidden"] * 3


@pytest.mark.parametrize(
    "today", [None, 20261218, True, "2026-13-01", "yesterday", "", "0001-01-01", "9999-12-31"]
)
def test_a_bad_date_is_refused(vault: VaultService, today: object) -> None:  # noqa: F811
    """Also a date so far off that the lists can't count from it; the value isn't repeated."""
    vault.brief_uid = 0
    answer = _ask(vault, today=today)
    assert answer["error"] == "bad_request"
    assert not today or str(today) not in json.dumps(answer)
