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
    "gate",
    "local_queue",
    "memory",
    "ops",
    "people",
    "personal",
    "records",
    "session",
    "shell",
    "status",
    "updates",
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

SOURCE_LABELS: dict[str, str] = {}
"""Plain words for each backend method, for the "Not built yet" list on a partly built page."""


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
