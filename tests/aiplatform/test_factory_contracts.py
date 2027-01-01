"""Pins the dev factory's guard contracts that queued local-agent tasks fill in (decision 259).

Queue tasks mu1-mu4, dc1-dc4, vd1-vd2, mp1-mp3 and rj1-rj3 write function bodies only. The
docstrings, signatures and constants in ``scripts/local-coder/`` ``mutate``, ``diffcheck``,
``verdict``, ``merge_policy``, ``review_job``, ``gates``, ``heal``, ``repo_map``,
``directed``, ``verify_gates``, ``export_privacy``, ``local_review``, ``review_window``,
``work_plan``, ``work_items``, ``suggest_schedule`` and ``seeded_review`` are the contract:
they decide what the factory may merge without Claude, so a task that rewrites them must fail in
the queue. Changing them on purpose is a reviewed change: run ``ruff format`` first, then update
the pins here in the same change.
"""

import hashlib
import importlib.util
import inspect
import sys
from pathlib import Path
from types import ModuleType

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))  # integrator imports its siblings by name
CONTRACTS = {
    "mutate": "05e8a50d949b9fd4",
    "diffcheck": "52601a65536b9f33",
    "verdict": "2f8e2e41a0359304",
    "review_job": "b243e0eecbb1307f",
    "merge_policy": "edbc3e1a327bbf08",
    "spec_check": "8846b8665e43ee11",
    "github_client": "4601bca9cfb8ff48",
    "integrator": "87fb7509c2b93405",
    "validator": "d63d1f357ab7ba44",
    "gates": "6a86426711d553db",
    "heal": "1e31b1d08283613a",
    "repo_map": "29f5f5a107bbf09d",
    "verify_gates": "41647f7971982ef9",
    "export_privacy": "87019d02d04547d2",
    "local_review": "012eaa0ec1d2a276",
    "review_window": "6680962d2e702cf0",
    "work_plan": "aeda0f7521529a43",
    "work_items": "56b059a154eeaf4f",
    "outbox": "6f3ca5de7d78855e",
    "job_requests": "4a12bb0502f8d800",
    "ci_report": "01e0d083590621e1",
    "factory_pass": "fadefdabdb967c27",
    "seeded_review": "5aa84409984b2db1",
    "suggest_schedule": "d14527898965fa0c",
    "main_heal": "da04efb10c070174",
    "rollback": "21ba7a50bee54341",
    "attention": "643ced45f7cffde4",
    "weekly_numbers": "219b5d8572f3a2de",
    "directed": "d2835568cee373e7",
}
SRC_CONTRACTS = {
    "aiplatform.chat_files.extract": "2123db3aad516801",
    "aiplatform.chat_files.pdf_child": "22c7d19f92a78c70",
    "aiplatform.chat_files.read": "2bf86a7d76cb643a",
    "aiplatform.pipeline_engine.file_box": "50bc034868b18740",
    "aiplatform.pipeline_engine.lead_files": "d0698e37a1d85f3a",
    "aiplatform.pipeline_engine.lead_web": "bc5d2a2d190d9b5f",
    "aiplatform.pipeline_engine.reply_links": "7e79202a475e1a08",
    "aiplatform.voice.speech": "6f8955f634cfd068",
    "aiplatform.wayfinder": "24537f394df4607f",
    "aiplatform.web_lookup.query": "2c8072deda2fa6de",
    "aiplatform.web_lookup.reading": "900cab5f6cf47e79",
    "aiplatform.web_lookup.rounds": "4ea7149a628189c2",
    "aiplatform.web_lookup.screen": "17b9ef7e37492239",
    "aiplatform.web_lookup.search": "79a4d024f89e22f2",
    "aiplatform.web_lookup.service": "9934aea95023f342",
    "aiplatform.web_lookup.sift": "a59c263532389137",
    "aiplatform.web_lookup.transport": "d12cb8bc769bae56",
    "aiplatform.web_lookup.weather": "98c6abb8bebfdc54",
}
"""Interface stubs under ``src/`` that queue tasks fill in, by import name."""


def _load(name: str) -> ModuleType:
    """Load ``scripts/local-coder/<name>.py`` by path (the folder is not a package)."""
    spec = importlib.util.spec_from_file_location(f"factory_{name}", LOCAL_CODER / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their module by name
    spec.loader.exec_module(module)
    return module


def _contract(module: ModuleType) -> str:
    """The module's public contract as one digest (parameter names only, not annotations)."""
    parts = []
    for name, obj in sorted(vars(module).items()):
        if name.startswith("_"):
            continue
        own = getattr(obj, "__module__", None) == module.__name__
        if own and (inspect.isfunction(obj) or inspect.isclass(obj)):
            parts.append(name + ":" + (inspect.getdoc(obj) or ""))
            if inspect.isfunction(obj):
                parts.append(",".join(inspect.signature(obj).parameters))
            elif hasattr(obj, "__dataclass_fields__"):
                parts.append(",".join(obj.__dataclass_fields__))
        elif name.isupper():
            parts.append(name + "=" + repr(obj))
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:16]


@pytest.mark.parametrize("name", sorted(CONTRACTS))
def test_factory_contracts_are_unchanged(name: str) -> None:
    """Queue tasks write bodies only; contracts, shapes and constants stay as reviewed."""
    assert _contract(_load(name)) == CONTRACTS[name]


@pytest.mark.parametrize("name", sorted(SRC_CONTRACTS))
def test_src_contracts_are_unchanged(name: str) -> None:
    """The same pin for interface stubs that live in the ``aiplatform`` package."""
    assert _contract(importlib.import_module(name)) == SRC_CONTRACTS[name]
