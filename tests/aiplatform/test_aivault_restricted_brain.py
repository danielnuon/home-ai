"""Restricted areas and notes reach Brain only through self.stepped_up."""

import json
from datetime import UTC, date, datetime
from pathlib import Path

from aiplatform.aivault.service import AREAS, VIEW_GRANT_S, VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import SUBDIRS, class_dir

BRAIN, TOOLS = 466, 462
TODAY = date(2026, 12, 18)


def _note(note_type: str, area: str, title: str, **extra: str) -> str:
    lines = [f"type: {note_type}", f"area: {area}", *(f"{k}: {v}" for k, v in extra.items())]
    return "---\n" + "\n".join(lines) + f"\n---\n\n# {title}\n\nBody of {title}.\n"


def _service(tmp_path: Path, now: list[float]) -> VaultService:
    """A vault with a restricted project, indexed, with a good proof gate."""
    for cls in DataClass:
        for sub in SUBDIRS[cls]:
            (class_dir(tmp_path, cls) / sub).mkdir(parents=True)
    (tmp_path / "_system").mkdir()
    tax = class_dir(tmp_path, DataClass.RESTRICTED) / "projects" / "taxes.md"
    tax.write_text(
        _note("project", "finances", "Secret tax plan", status="active", due="2026-12-01")
    )
    return VaultService(
        tmp_path,
        BRAIN,
        TOOLS,
        redeem_view_proof=lambda p: p == "good",
        clock=lambda: now[0],
        today=lambda: TODAY,
    )


def test_brain_note_restricted_no_proof(tmp_path: Path) -> None:
    """brain.note for cls=restricted with no proof raises step_up_required."""
    svc = _service(tmp_path, [100.0])
    assert set(svc.refresh()) == set(DataClass)
    answer = svc.handle(
        BRAIN, {"op": "brain.note", "cls": "restricted", "rel": "projects/taxes.md"}
    )
    assert answer["error"] == "step_up_required"


def test_brain_note_restricted_bad_proof(tmp_path: Path) -> None:
    """With proof=bad -> step_up_required; with proof=good -> ok and the title."""
    svc = _service(tmp_path, [100.0])
    assert set(svc.refresh()) == set(DataClass)
    answer = svc.handle(
        BRAIN, {"op": "brain.note", "cls": "restricted", "rel": "projects/taxes.md", "proof": "bad"}
    )
    assert answer["error"] == "step_up_required"
    answer = svc.handle(
        BRAIN,
        {"op": "brain.note", "cls": "restricted", "rel": "projects/taxes.md", "proof": "good"},
    )
    assert answer["ok"] and answer["title"] == "Secret tax plan"


def test_brain_note_restricted_second_read_ok(tmp_path: Path) -> None:
    """After a good proof, a second restricted note read with no proof is ok (grant)."""
    svc = _service(tmp_path, [100.0])
    assert set(svc.refresh()) == set(DataClass)
    svc.handle(
        BRAIN,
        {"op": "brain.note", "cls": "restricted", "rel": "projects/taxes.md", "proof": "good"},
    )
    answer = svc.handle(
        BRAIN, {"op": "brain.note", "cls": "restricted", "rel": "projects/taxes.md"}
    )
    assert answer["ok"] and answer["title"] == "Secret tax plan"


def test_brain_note_public_never_calls_redeemer(tmp_path: Path) -> None:
    """Reading a public note never calls the redeemer."""
    calls: list[str] = []
    svc = _service(tmp_path, [100.0])
    svc.redeem_view_proof = lambda p: (calls.append(p), True)[1]
    site = class_dir(tmp_path, DataClass.PUBLIC) / "projects" / "site.md"
    site.write_text(_note("project", "side-projects", "Site", status="active"))
    assert set(svc.refresh()) == set(DataClass)
    request = {"op": "brain.note", "cls": "public", "rel": "projects/site.md", "proof": "good"}
    answer = svc.handle(BRAIN, request)
    assert (answer["ok"], answer["title"], calls) == (True, "Site", [])


def test_brain_area_finances_no_proof(tmp_path: Path) -> None:
    """brain.area finances without proof -> step_up_required; with good -> ok, cls=restricted."""
    svc = _service(tmp_path, [100.0])
    assert set(svc.refresh()) == set(DataClass)
    answer = svc.handle(BRAIN, {"op": "brain.area", "slug": "finances"})
    assert answer["error"] == "step_up_required"
    answer = svc.handle(BRAIN, {"op": "brain.area", "slug": "finances", "proof": "good"})
    assert answer["ok"] and answer["cls"] == "restricted"
    assert (answer["slug"], answer["name"]) == ("finances", AREAS["finances"][0])
    assert any(item["rel"] == "projects/taxes.md" for item in answer["open_projects"])


def test_brain_area_health_no_notes(tmp_path: Path) -> None:
    """brain.area health (restricted, no notes) with a grant -> not_found."""
    svc = _service(tmp_path, [100.0])
    assert set(svc.refresh()) == set(DataClass)
    answer = svc.handle(BRAIN, {"op": "brain.area", "slug": "health", "proof": "good"})
    assert answer["error"] == "not_found"


def test_brain_areas_locked_no_grant(tmp_path: Path) -> None:
    """brain.areas without a grant: restricted cards are locked, all counts 0, no Secret."""
    svc = _service(tmp_path, [100.0])
    assert set(svc.refresh()) == set(DataClass)
    answer = svc.handle(BRAIN, {"op": "brain.areas"})
    restricted = [a for a in answer["areas"] if a["cls"] == "restricted"]
    names = {card["slug"]: card["name"] for card in restricted}
    assert names == {slug: AREAS[slug][0] for slug in ("finances", "health", "rental")}
    for card in restricted:
        assert card["locked"] is True
        for name in ("open_projects", "overdue", "due_soon", "waiting", "obligations"):
            assert card[name] == 0
    assert "Secret" not in json.dumps(answer)


def test_brain_areas_unlocked_with_grant(tmp_path: Path) -> None:
    """brain.areas with a live grant: finances is unlocked with open_projects == 1."""
    svc = _service(tmp_path, [100.0])
    assert set(svc.refresh()) == set(DataClass)
    # First establish a grant via a restricted note read
    svc.handle(
        BRAIN,
        {"op": "brain.note", "cls": "restricted", "rel": "projects/taxes.md", "proof": "good"},
    )
    answer = svc.handle(BRAIN, {"op": "brain.areas"})
    finances = next(a for a in answer["areas"] if a["slug"] == "finances")
    assert finances["locked"] is False
    assert finances["open_projects"] == 1
    # last_activity reflects the synthetic file's mtime
    mtime = (tmp_path / "restricted" / "projects" / "taxes.md").stat().st_mtime
    assert finances["last_activity"] == datetime.fromtimestamp(mtime, UTC).isoformat()
    # A missing restricted area has zero counts and no last_activity
    rental = next(a for a in answer["areas"] if a["slug"] == "rental")
    for name in ("open_projects", "overdue", "due_soon", "waiting", "obligations"):
        assert rental[name] == 0
    assert rental["last_activity"] is None


def test_brain_today_no_secret(tmp_path: Path) -> None:
    """brain.today never contains Secret, with or without a grant."""
    svc = _service(tmp_path, [100.0])
    assert set(svc.refresh()) == set(DataClass)
    # Before the grant: no proof, areas are locked
    svc.handle(BRAIN, {"op": "brain.areas"})
    today = svc.handle(BRAIN, {"op": "brain.today"})
    text = json.dumps(today)
    assert "Secret" not in text
    # During the grant: establish via restricted note read with proof good
    svc.handle(
        BRAIN,
        {"op": "brain.note", "cls": "restricted", "rel": "projects/taxes.md", "proof": "good"},
    )
    today = svc.handle(BRAIN, {"op": "brain.today"})
    text = json.dumps(today)
    assert "Secret" not in text
    assert "taxes.md" not in text


def test_brain_areas_locked_with_proof_no_redeemer(tmp_path: Path) -> None:
    """brain.areas with proof=good but no grant: locked, zero redeemer calls, no unlock."""
    calls: list[str] = []
    svc = _service(tmp_path, [100.0])
    svc.redeem_view_proof = lambda p: (calls.append(p), True)[1]
    assert set(svc.refresh()) == set(DataClass)
    # Pass proof but without a prior grant; areas stay locked
    svc.handle(BRAIN, {"op": "brain.areas", "proof": "good"})
    restricted = [
        a for a in svc.handle(BRAIN, {"op": "brain.areas"})["areas"] if a["cls"] == "restricted"
    ]
    for card in restricted:
        assert card["locked"] is True
        for name in ("open_projects", "overdue", "due_soon", "waiting", "obligations"):
            assert card[name] == 0
    # The redeemer was never called because brain.areas with proof but no grant
    # does not trigger stepped_up (proof is only used in brain.note and brain.area)
    assert calls == []


def test_brain_areas_locked_after_grant_expires(tmp_path: Path) -> None:
    """After the clock passes VIEW_GRANT_S, brain.areas is locked again."""
    svc = _service(tmp_path, [100.0])
    assert set(svc.refresh()) == set(DataClass)
    # Establish a grant via a restricted note read with proof good
    svc.handle(
        BRAIN,
        {"op": "brain.note", "cls": "restricted", "rel": "projects/taxes.md", "proof": "good"},
    )
    # Grant is live: finances is unlocked
    answer = svc.handle(BRAIN, {"op": "brain.areas"})
    finances = next(a for a in answer["areas"] if a["slug"] == "finances")
    assert finances["locked"] is False
    # Advance clock past the grant window
    svc.clock = lambda: 100.0 + VIEW_GRANT_S
    answer = svc.handle(BRAIN, {"op": "brain.areas"})
    restricted = [a for a in answer["areas"] if a["cls"] == "restricted"]
    assert len(restricted) == 3
    for card in restricted:
        assert card["locked"] is True
        for name in ("open_projects", "overdue", "due_soon", "waiting", "obligations"):
            assert card[name] == 0
        assert card["last_activity"] is None


def test_the_kill_switch_locks_everything_again(tmp_path: Path) -> None:
    """A live grant ends at once: the note, the area and the card are locked."""
    svc = _service(tmp_path, [100.0])
    assert set(svc.refresh()) == set(DataClass)
    note = {"op": "brain.note", "cls": "restricted", "rel": "projects/taxes.md"}
    assert svc.handle(BRAIN, note | {"proof": "good"})["ok"]
    svc.killed = lambda: True
    assert svc.handle(BRAIN, note)["error"] == "step_up_required"
    area = {"op": "brain.area", "slug": "finances"}
    assert svc.handle(BRAIN, area)["error"] == "step_up_required"
    cards = {a["slug"]: a for a in svc.handle(BRAIN, {"op": "brain.areas"})["areas"]}
    assert (cards["finances"]["locked"], cards["finances"]["open_projects"]) == (True, 0)
