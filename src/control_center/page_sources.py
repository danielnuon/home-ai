"""Which backend methods serve each API route, and whether each is real or sample data.

The installed Brain must flag a page while any of it still comes from the mock world, and open it
once all of it is real (decision 222). Hand-kept page states drifted twice (Work Threads hidden on
12-10, Today hidden and a sample review shown on 12-11), so this module works the state out from
the code instead (plan: project-files brain-page-states/plan.md):

1. `route_sources` reads the route modules with `ast` and lists the `backends.<attr>.<method>`
   calls each route makes, following helper functions in `control_center` that it calls.
2. `defining_class` finds which class serves a method on the composed backends, following the
   `_inner` backend of a `__getattr__` forwarder such as `EngineWork`.
3. `is_real` says whether that class reads a real service. Mock classes read the mock world;
   `WORLD_BACKED` lists the few mock methods whose world data only real actions fill.
"""

import ast
import importlib
import inspect
from collections.abc import Iterable
from pathlib import Path
from types import ModuleType
from typing import Any

from control_center.backends.protocols import Backends

MOCK_PACKAGE = "control_center.backends.mock"
"""Classes in this package read the mock world or its fixtures."""

ROUTE_MODULES = (
    "accounts",
    "build_progress",
    "finder",
    "gate",
    "ideas",
    "local_queue",
    "media",
    "memory",
    "ops",
    "people",
    "personal",
    "personas",
    "records",
    "requests",
    "session",
    "shell",
    "speech",
    "status",
    "updates",
    "vault",
    "work",
)
"""Modules under `control_center.routes` that define API routes."""

HTTP_METHODS = frozenset({"get", "post", "put", "patch", "delete"})

WORLD_BACKED: dict[str, str] = {
    "status.security": "On live data it returns only the gate's state that GateBridge mirrors "
    "into the world (kill switch, workspaces, passkeys); tiles, flags and audit are empty.",
}
"""Mock methods that count as real on live data, each with the reason. A method belongs here only
when, on the installed Brain, its world data is filled by a real service and never by a fixture;
`tests/control_center/test_page_sources.py` checks each is empty on a fresh live world."""


SAMPLE_IN_REAL: dict[str, str] = {
    "gate.allow_recipient": "GateBridge refuses allowlisting from a gate card (not built yet); "
    "only a mock-world card reaches the mock.",
    "status.models": "EngineStatus.models keeps the token panel, candidates, routing and "
    "selection from the fixtures (super().models()).",
}
"""Methods of real classes that still return fixture data on live, with what they keep. They
count as sample data until they blank those parts on live data. `test_page_sources.py` fails
when a real class calls a mock method through `super()` or reads `backends.mock.fixtures`
without an entry here or in `MASKED_ON_LIVE`."""

MASKED_ON_LIVE: dict[str, str] = {
    "chat.thread": "Reads the leads' names from chat_fixtures.LEADS, which is configuration.",
    "engine.personal": "OpsEngine.personal empties the fixture cases and records on live data.",
    "engine.work_board": "The inner board has no fixture reviews on live data; EngineWork "
    "replaces threads, items and the WIP count.",
    "gate.alert_action": "Only a simulated world can update a fixture alert.",
    "gate.alerts": "Only a simulated world can read fixture alerts. Live data uses the queue.",
    "gate.decide": "Gate cards go to the gate; only a mock-world card (none on live data) reaches "
    "the mock.",
    "gate.edit_draft": "Gate cards are refused; only a mock-world card (none on live data) reaches "
    "the mock.",
    "gate.list_approvals": "The gate's cards, then the world's, which holds none on live data.",
    "gate.toggle_batch_message": "Gate batches stay in GateBridge; only a mock-world card (none "
    "on live data) reaches the mock.",
    "gate.undo_decision": "Gate cards are undone at the gate; only a mock-world card (none on live "
    "data) reaches the mock.",
    "gate.platform_state": "Reads the world after GateBridge mirrors the gate's state into it.",
    "gate.restart_service": "Checks the id against the service list, which is configuration.",
    "gate.resume_all": "Mirrors the gate's answer, as platform_state.",
    "gate.resume_workspace": "Mirrors the gate's answer, as platform_state.",
    "gate.settings": "GateBridge loads the gate's settings into the world first.",
    "gate.stop_all": "Mirrors the gate's answer, as platform_state.",
    "gate.stop_workspace": "Mirrors the gate's answer, as platform_state.",
    "status.backups": "Takes only the paid offsite switch, read from the gate's settings.",
}
"""Real-class methods that reach mock code but return nothing made up on live data, each with
the reason (for the lint in `test_page_sources.py`)."""

SOURCE_LABELS: dict[str, str] = {
    "chat.branch": "branching chats",
    "chat.drop_later": "removing saved messages",
    "chat.keep": "keeping chats",
    "chat.rename": "renaming chats",
    "chat.pin": "pinning chats",
    "chat.archive": "archiving chats",
    "chat.put_back": "putting chats back",
    "chat.delete": "deleting chats",
    "chat.purge": "deleting chats for good",
    "chat.remember": "remembering chats",
    "chat.set_learning": "setting chat learning",
    "chat.switch": "switching chats",
    "chat.thread": "the chat thread",
    "engine.add_case_note": "adding case notes",
    "engine.add_record": "adding records",
    "engine.agenda": "the agenda",
    "engine.case_action": "case actions",
    "engine.create_case": "creating cases",
    "engine.create_obligation": "creating obligations",
    "engine.delete_record": "deleting records",
    "engine.delete_rule": "deleting rules",
    "engine.directory": "the directory",
    "engine.discard_prune_plan": "discarding prune plans",
    "engine.doc_page": "the doc page",
    "engine.docs": "the docs",
    "engine.domain_detail": "domain details",
    "engine.edit_idea": "editing ideas",
    "engine.edit_record": "editing records",
    "engine.edit_rule": "editing rules",
    "engine.end_pool_mode": "ending pool mode",
    "engine.figure_sources": "the figure sources",
    "engine.finance": "finance figures",
    "engine.finance_close": "one monthly close",
    "engine.finance_closes": "the monthly closes",
    "engine.finance_recap": "one monthly recap",
    "engine.finance_recaps": "the monthly recaps",
    "engine.guide_ask": "asking the guide",
    "engine.import_statement": "importing statements",
    "engine.intervene": "intervening",
    "engine.interview_answer": "interview answers",
    "engine.interview_confirm": "interview confirmations",
    "engine.interview_restart": "restarting interviews",
    "engine.item_detail": "item details",
    "engine.library": "the library",
    "engine.library_ask": "asking the library",
    "engine.library_search": "library searches",
    "engine.live_tasks": "live tasks",
    "engine.maintenance": "maintenance",
    "engine.make_prune_plan": "making prune plans",
    "engine.metrics": "the metrics",
    "engine.move_thread": "moving threads",
    "engine.offline_pack": "offline packs",
    "engine.personal": "personal items",
    "engine.pin_family": "pinning families",
    "engine.pressure_drill": "pressure drills",
    "engine.purge_from_trash": "purging from trash",
    "engine.reassign_case": "reassigning cases",
    "engine.reopen_finding": "reopening findings",
    "engine.reopen_idea": "reopening ideas",
    "engine.reopen_thread": "reopening threads",
    "engine.request_doc_change": "requesting doc changes",
    "engine.resolve_thread": "resolving threads",
    "engine.restore_from_trash": "restoring from trash",
    "engine.retire_product": "retiring products",
    "engine.run_health_check": "running health checks",
    "engine.run_job": "running jobs",
    "engine.run_restore_drill": "running restore drills",
    "engine.run_selection": "running selections",
    "engine.schedule": "the schedule",
    "engine.search": "searching",
    "engine.service_log": "the service log",
    "engine.set_checklist": "setting checklists",
    "engine.set_idea_paused": "pausing ideas",
    "engine.set_idea_priority": "setting idea priorities",
    "engine.set_item_paused": "pausing items",
    "engine.set_item_priority": "setting item priorities",
    "engine.set_job_paused": "pausing jobs",
    "engine.set_job_time": "setting job times",
    "engine.set_maintenance_running": "starting maintenance",
    "engine.set_pool_mode": "setting pool mode",
    "engine.setting_impact": "setting impacts",
    "engine.setting_outcomes": "setting outcomes",
    "engine.setup_action": "setup actions",
    "engine.setup_steps": "setup steps",
    "engine.submit_idea": "submitting ideas",
    "engine.suggest_role": "suggesting roles",
    "engine.task_detail": "task details",
    "engine.threads": "the threads",
    "engine.toggle_fix_reverted": "marking fixes reverted",
    "engine.trash": "the trash",
    "engine.undo_change": "undoing changes",
    "engine.upload_document": "uploading documents",
    "engine.withdraw_idea": "withdrawing ideas",
    "engine.wont_fix": "marking won't fix",
    "engine.work_board": "the work board",
    "finder.latest": "tests of other models",
    "gate.acknowledge": "acknowledging alerts",
    "gate.add_contact": "adding contacts",
    "gate.add_passkey": "adding passkeys",
    "gate.add_principal": "adding principals",
    "gate.add_voice_profile": "adding voice profiles",
    "gate.alert_action": "alert actions",
    "gate.alerts": "the alerts",
    "gate.allow_recipient": "allowing recipients",
    "gate.ask_permission": "asking permission",
    "gate.change_setting": "changing settings",
    "gate.connect": "connecting",
    "gate.contact_detail": "contact details",
    "gate.contacts": "the contacts",
    "gate.create_step_up_challenge": "creating step up challenges",
    "gate.decide": "deciding approval cards",
    "gate.decide_proposal": "deciding proposals",
    "gate.delete_voice_profile": "deleting voice profiles",
    "gate.disconnect": "disconnecting",
    "gate.edit_contact": "editing contacts",
    "gate.edit_draft": "editing drafts",
    "gate.export_audit": "exporting audits",
    "gate.export_data": "exporting data",
    "gate.list_approvals": "listing approvals",
    "gate.list_decisions": "listing decisions",
    "gate.map_principal": "mapping principals",
    "gate.merge_contact": "merging contacts",
    "gate.passkey_options": "passkey options",
    "gate.platform_state": "the platform state",
    "gate.preview_voice_profile": "previewing voice profiles",
    "gate.regenerate_recovery_codes": "regenerating recovery codes",
    "gate.remove_contact": "removing contacts",
    "gate.remove_passkey": "removing passkeys",
    "gate.remove_principal": "removing principals",
    "gate.remove_secret": "removing secrets",
    "gate.render_voice_profile": "rendering voice profiles",
    "gate.reopen": "reopening",
    "gate.request_restore": "requesting restores",
    "gate.reset_totp": "resetting the TOTP code",
    "gate.restart_service": "restarting services",
    "gate.resume_all": "resuming all",
    "gate.resume_workspace": "resuming workspaces",
    "gate.revert_setting": "reverting settings",
    "gate.run_prune": "running prune",
    "gate.save_setup_secret": "saving setup secrets",
    "gate.set_employee_enabled": "enabling employees",
    "gate.set_secret": "setting secrets",
    "gate.set_trust": "setting trust",
    "gate.settings": "the settings",
    "gate.sign_out_device": "signing out devices",
    "gate.stop_all": "stopping all",
    "gate.stop_workspace": "stopping workspaces",
    "gate.test_connection": "testing connections",
    "gate.toggle_batch_message": "toggling batch messages",
    "gate.undo_decision": "undoing decisions",
    "gate.undo_remove_principal": "undoing principal removals",
    "gate.verify_step_up": "verifying step up",
    "gate.veto": "vetoing",
    "gate.write_ark_drive": "writing the ark drive",
    "ideas.answer": "answering the planner",
    "ideas.check": "checking an idea on the web",
    "ideas.confirm": "sending ideas to the factory",
    "ideas.frame": "framing ideas",
    "ideas.get": "the idea chat",
    "ideas.recent": "the list of idea chats",
    "ideas.revise": "changing a framed idea",
    "ideas.start": "starting idea chats",
    "local_queue.decisions": "the agents' stated reasons",
    "local_queue.overview": "the local queue overview",
    "local_queue.run": "the local queue job timelines",
    "media.cancel": "cancelling pictures",
    "media.delete": "deleting pictures",
    "media.file": "the picture files",
    "media.make": "asking for pictures",
    "media.page": "the pictures and their queue",
    "media.restore": "putting pictures back",
    "memory.add": "adding to memory",
    "memory.confirm": "confirming memory",
    "memory.dismiss": "dismissing memory",
    "memory.edit": "editing memory",
    "memory.forget": "forgetting memory",
    "memory.overview": "the memory overview",
    "memory.restore": "restoring memory",
    "memory.set_paused": "pausing memory",
    "personas.get": "a persona file",
    "personas.overview": "the persona files",
    "releases.challenge": "release challenges",
    "releases.install": "installing releases",
    "releases.overview": "the releases overview",
    "requests.approve": "approving requirements",
    "requests.cancel": "cancelling requests",
    "requests.get": "a request's requirements",
    "requests.overview": "the requests",
    "speech.overview": "whether speech works",
    "speech.speak": "reading replies aloud",
    "speech.transcribe": "dictation",
    "status.backups": "the backups",
    "status.connections": "the connections",
    "status.health_metrics": "the health figures",
    "status.models": "the models",
    "status.security": "security status",
    "status.services": "the services",
    "status.spend": "the spend",
    "status.subsystem_tiles": "the subsystem tiles",
    "status.system": "the system",
    "status.voice": "voice status",
    "vault.area": "one area's rollup",
    "vault.areas": "the vault's area rollups",
    "vault.capture": "saving a quick note",
    "vault.file_capture": "filing a quick note",
    "vault.note": "a vault note",
    "vault.recent": "the newest notes and drafts",
    "vault.search": "searching notes",
    "vault.today": "the vault section of Today",
    "vault_jobs.start": "starting a job on notes",
}


def source_label(source: str) -> str:
    """Plain words for `source` ("attr.method"): its label, else the method name in words."""
    return SOURCE_LABELS.get(source) or source.split(".", 1)[1].replace("_", " ")


def _backend_calls(node: ast.AST) -> set[str]:
    """Every `backends.<attr>.<method>` reference under `node`, as "attr.method"."""
    found: set[str] = set()
    for sub in ast.walk(node):
        if (
            isinstance(sub, ast.Attribute)
            and isinstance(sub.value, ast.Attribute)
            and isinstance(sub.value.value, ast.Name)
            and sub.value.value.id == "backends"
        ):
            found.add(f"{sub.value.attr}.{sub.attr}")
    return found


def _called_names(node: ast.AST) -> set[str]:
    """Names of plain functions called under `node`, such as `build_today`."""
    return {
        sub.func.id
        for sub in ast.walk(node)
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name)
    }


def _helper(module: ModuleType, name: str) -> tuple[ModuleType, ast.FunctionDef] | None:
    """The `control_center` function `name` refers to in `module`, with its parsed body."""
    target = getattr(module, name, None)
    if not inspect.isfunction(target) or not target.__module__.startswith("control_center"):
        return None
    home = importlib.import_module(target.__module__)
    tree = ast.parse(inspect.getsource(home))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == target.__name__:
            return home, node
    return None


def _function_sources(
    module: ModuleType, func: ast.FunctionDef, seen: set[tuple[str, str]]
) -> set[str]:
    """Backend calls in `func` and in the `control_center` helpers it calls, however deep."""
    key = (module.__name__, func.name)
    if key in seen:
        return set()
    seen.add(key)
    sources = _backend_calls(func)
    for name in _called_names(func):
        found = _helper(module, name)
        if found is not None:
            sources |= _function_sources(*found, seen)
    return sources


def _route(decorator: ast.expr) -> tuple[str, str] | None:
    """`(METHOD, path)` for a `@router.<method>("<path>")` decorator, else None."""
    if not (
        isinstance(decorator, ast.Call)
        and isinstance(decorator.func, ast.Attribute)
        and decorator.func.attr in HTTP_METHODS
        and decorator.args
        and isinstance(decorator.args[0], ast.Constant)
        and isinstance(decorator.args[0].value, str)
    ):
        return None
    return decorator.func.attr.upper(), decorator.args[0].value


def route_sources(modules: Iterable[str] = ROUTE_MODULES) -> dict[str, list[str]]:
    """Every route as "METHOD /path", with the backend methods it calls, sorted.

    Args:
        modules: Route module names under `control_center.routes`.

    Returns:
        The map, routes sorted, each with its sources sorted.
    """
    found: dict[str, list[str]] = {}
    for name in modules:
        module = importlib.import_module(f"control_center.routes.{name}")
        tree = ast.parse(Path(inspect.getfile(module)).read_text())
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
        for node in functions:
            routes = [r for r in map(_route, node.decorator_list) if r is not None]
            sources = sorted(_function_sources(module, node, set())) if routes else []
            found.update({f"{method} {path}": sources for method, path in routes})
    return dict(sorted(found.items()))


def defining_class(backend: Any, method: str) -> type | None:
    """The class whose code runs for `backend.method`, following `_inner` forwarders."""
    for cls in type(backend).__mro__:
        if method in vars(cls):
            return cls
    inner = getattr(backend, "_inner", None)
    return None if inner is None else defining_class(inner, method)


def is_real(backends: Backends, source: str) -> bool:
    """Whether `source` ("attr.method") reads a real service on these backends."""
    if source in WORLD_BACKED:
        return True
    if source in SAMPLE_IN_REAL:
        return False
    attr, method = source.split(".", 1)
    cls = defining_class(getattr(backends, attr), method)
    return cls is not None and not cls.__module__.startswith(MOCK_PACKAGE)
