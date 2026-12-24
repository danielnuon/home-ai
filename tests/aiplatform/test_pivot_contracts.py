"""Pins the pivot contracts that queued local-agent tasks fill in, and checks Claude's parts.

Queue tasks me1-me2 (memory export) and dj1-dj3 (draft runner) write function bodies only. The
docstrings, signatures and constants are the contract and stay Claude's. ``cli_config`` and
``check_job`` are security code Claude wrote; they are pinned by exact source. Changing them on
purpose is Claude's job: run ``ruff format`` first, then update the pins in the same change.
"""

import hashlib
import importlib
import importlib.util
import inspect
from pathlib import Path

import pytest

from aiplatform.inference.families import Family
from aiplatform.isolation import cli_config
from aiplatform.jobs import draft_runner
from aiplatform.jobs.draft_runner import DraftJob, JobError, check_job
from aiplatform.personas import Persona
from aiplatform.tool_server.identity import DataClass

MODULE_CONTRACTS = {
    "aiplatform.operations.finance_closes": "2e85af36f367116b",
    "control_center.backends.queue_alerts": "6f6ecdc0c770375d",
    "aiplatform.vault.memory_export": "4833c46fc76ea50c",
    "aiplatform.jobs.draft_runner": "17015a7a19fd2cea",
    "aiplatform.vault.watch": "24c67f2d047b85fe",
    "aiplatform.aivault.client": "76ee6e1600227eb6",
    "aiplatform.aivault.changes": "17040d5e32548980",
    "aiplatform.aivault.suggestions": "1586fc0b3351ff80",
    "aiplatform.aivault.suggested_edits": "ea750002628e8afc",
    "aiplatform.aivault.candidates": "5ded54adae85cbec",
    "aiplatform.aivault.suggest_desk": "1c94a5fcd84073e4",
    "aiplatform.jobs.suggest": "8681d8cfca79c43b",
    "aiplatform.tool_server.vault_tools": "9038d57f97374314",
    "aiplatform.aivault.service": "f34942c8083ca883",
    "aiplatform.jobs.__main__": "547af982ee2ef605",
    "aiplatform.inference.mlx_batch": "0b220a5d59062478",
    "aiplatform.jobs.idea_chat": "0ea5529fb8e095df",
    "aiplatform.jobs.idea_sessions": "842d86c10923041e",
    "control_center.backends.mock.ideas": "01e1bc4f9136c4df",
    "control_center.backends.outbox": "92bad6839860b378",
    "control_center.backends.job_outbox": "7919419d0af442e4",
    "control_center.backends.ideas": "a980223d6fcfca11",
    "control_center.backends.requests": "fe8c9cccecf3443b",
    "control_center.backends.mock.requests": "daab31ad8757f443",
    "aiplatform.aivault.listings": "75a7ba38751e93a2",
    "aiplatform.aivault.filing": "86d8363b6dd4a5e7",
    "aiplatform.personal.vault_source": "d83d33d11d3e09b8",
    "aiplatform.vault.acceptance": "83ea032892b3c0ce",
    "aiplatform.vault.cutover": "42bc14e9a5b00672",
    "aiplatform.vault.migration_run": "7ea3cf3e6654930c",
    "aiplatform.vault.migration_source": "456c49c56c0c2dcb",
    "aiplatform.vault.migration_write": "51cfd84fc6ae3927",
    "aiplatform.pipeline_engine.build_view": "9cce940168dfe167",
    "aiplatform.pipeline_engine.build_orders": "c7ac995c733d6d07",
    "control_center.backends.build_orders": "ca9118d1b50c4170",
}
OCCUPANCY = "f836fe4b40e81128"
"""``scripts/local-coder/occupancy.py`` (not a package; loaded by path)."""
BENCH = "389817271b4a0460"
"""``scripts/local-coder/bench_parallel.py`` (R-64; queue tasks bp1-bp3 write its bodies)."""
SOURCES = {
    "cli_config": "bba642b33489bbec",
    "check_job": "d7f96e0d21e2f2da",
}


def _digest(value: object) -> str:
    """The pin digest of a value."""
    return hashlib.sha256(str(value).encode()).hexdigest()[:16]


def _contract(module: object) -> str:
    """The module's public contract as one digest (parameter names only, not annotations)."""
    parts = []
    for name, obj in sorted(vars(module).items()):
        if name.startswith("_"):
            continue
        own = getattr(obj, "__module__", None) == getattr(module, "__name__", "")
        if own and (inspect.isfunction(obj) or inspect.isclass(obj)):
            parts.append(name + ":" + (inspect.getdoc(obj) or ""))
            if inspect.isfunction(obj):
                parts.append(",".join(inspect.signature(obj).parameters))
        elif name.isupper():
            parts.append(name + "=" + repr(obj))
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:16]


def _script(name: str) -> object:
    """A ``scripts/local-coder`` module loaded by path."""
    path = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_occupancy_contract_is_unchanged() -> None:
    """Queue tasks oc1-oc2 write bodies only; the gate's numbers and docstrings stay Claude's."""
    assert _contract(_script("occupancy")) == OCCUPANCY


def test_bench_contract_is_unchanged() -> None:
    """Queue tasks bp1-bp3 write bodies only; the stream-count rule stays Claude's (R-64)."""
    assert _contract(_script("bench_parallel")) == BENCH


@pytest.mark.parametrize("name", sorted(MODULE_CONTRACTS))
def test_module_contracts_are_unchanged(name: str) -> None:
    """Queue tasks write bodies only; contracts and constants stay Claude's."""
    assert _contract(importlib.import_module(name)) == MODULE_CONTRACTS[name]


def test_claude_written_sources_are_unchanged() -> None:
    """The CLI config check and the job class cap are Claude's; a queue task must not edit them."""
    assert _digest(inspect.getsource(cli_config)) == SOURCES["cli_config"]
    assert _digest(inspect.getsource(draft_runner.check_job)) == SOURCES["check_job"]


def _persona(class_max: DataClass = DataClass.INTERNAL, *, burst: bool = False) -> Persona:
    """A persona that may read up to ``class_max``."""
    return Persona(
        id="home-admin",
        name="Home admin",
        profile="P16",
        class_max=class_max,
        grants=frozenset({"records.read"}),
        model_family=Family.WRITE,
        prompt="You help.",
        burst=burst,
    )


def _job(**changes: object) -> DraftJob:
    """A valid internal draft job, with ``changes`` applied."""
    fields: dict[str, object] = {
        "id": "j1",
        "kind": "draft",
        "persona": _persona(),
        "cls": DataClass.INTERNAL,
        "title": "Roof email",
        "instructions": "Draft an email to the roofer.",
    }
    fields.update(changes)
    return DraftJob(**fields)  # type: ignore[arg-type]


def test_valid_job_passes() -> None:
    """A job within its persona's class runs."""
    check_job(_job())
    check_job(_job(cls=DataClass.PUBLIC, kind="summarize"))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"kind": "code"}, "unknown job kind"),
        ({"cls": DataClass.RESTRICTED}, "may read up to internal, not restricted"),
        ({"title": "  "}, "title and instructions"),
        ({"instructions": ""}, "title and instructions"),
        ({"inputs": ("x",) * 21}, "at most 20 inputs"),
    ],
)
def test_bad_jobs_are_refused(changes: dict[str, object], message: str) -> None:
    """A job above its class cap, of an unknown kind or badly formed never runs."""
    with pytest.raises(JobError, match=message):
        check_job(_job(**changes))


def test_restricted_job_needs_a_persona_that_never_bursts() -> None:
    """Restricted data never reaches a persona allowed to use the cloud burst."""
    persona = _persona(DataClass.RESTRICTED, burst=True)
    with pytest.raises(JobError, match="never bursts"):
        check_job(_job(persona=persona, cls=DataClass.RESTRICTED))
    check_job(_job(persona=_persona(DataClass.RESTRICTED), cls=DataClass.RESTRICTED))


def test_cli_config_mismatch_refuses() -> None:
    """A config differing in one byte from the generated one stops the job."""
    text = cli_config.generate("opencode", model_endpoint="http://shim/v1", model="m", grants=[])
    assert cli_config.check(text, text) == cli_config.digest(text)
    with pytest.raises(cli_config.ConfigMismatchError, match="does not start"):
        cli_config.check(text.replace('"network":false', '"network":true'), text)
