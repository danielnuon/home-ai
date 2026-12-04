"""The in-memory state every mock reads and writes.

In production each service owns its own store (spec 23): the gate owns `gate.db`, the engine owns
`tasks.db` and the personal databases. The mocks share one object instead, because the point of
the mocks is to show cross-service effects in Brain (stopping everything pauses the Live page,
turning on a paid feature changes Spend and Settings) without building the services.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from control_center.backends.mock.fixtures import (
    accounts,
    chat,
    contacts,
    gate,
    memory,
    ops,
    people,
    personal,
    records,
    settings,
    shell,
    work,
)
from control_center.backends.mock.fixtures import threads as thread_fixtures
from control_center.backends.mock.ops_state import OpsState
from control_center.backends.mock.threads import ThreadRecord
from control_center.contract.gate import Approval, CriticalDecision, Setting
from control_center.contract.memory import MemoryItem
from control_center.contract.people import Contact, ContactEvent, HouseholdMember
from control_center.contract.personal import AutomaticChange, Case, SetupStep, StatementImport
from control_center.contract.records import (
    ChecklistItem,
    DomainRecord,
    Obligation,
    Rule,
    SourceRow,
    UnmappedAccount,
)
from control_center.contract.shell import TrashItem
from control_center.contract.status import Job, MaintenanceFix
from control_center.contract.today import Alert, ChatMessage
from control_center.contract.work import (
    Employee,
    Idea,
    LifecycleProposal,
    LiveTask,
    Product,
    TranscriptEntry,
    WorkItem,
)
from control_center.events import EventBus

Clock = Callable[[], datetime]


def system_clock() -> datetime:
    """The current time in UTC."""
    return datetime.now(UTC)


@dataclass
class MockWorld:
    """Every piece of mutable mock state, keyed by id where the UI addresses objects by id."""

    bus: EventBus
    clock: Clock
    approvals: dict[str, Approval]
    decisions: dict[str, CriticalDecision]
    settings: dict[str, Setting]
    contacts: dict[str, Contact]
    household: dict[str, HouseholdMember]
    contact_history: dict[str, list[ContactEvent]]
    """Messages and approvals with each contact, newest first, by contact id."""
    tasks: dict[str, LiveTask]
    transcripts: dict[str, list[TranscriptEntry]]
    threads: dict[str, ThreadRecord]
    work_items: list[WorkItem]
    ideas: dict[str, Idea]
    products: dict[str, Product]
    employees: dict[str, Employee]
    proposals: dict[str, LifecycleProposal]
    cases: dict[str, Case]
    changes: dict[str, AutomaticChange]
    setup: dict[str, SetupStep]
    jobs: dict[str, Job]
    fixes: dict[str, MaintenanceFix]
    chats: dict[str, list[ChatMessage]]
    """Chat messages by conversation thread id: every branch, as a tree (`chat_tree.py`)."""
    chat_heads: dict[str, str]
    """The newest message of the branch on show in each conversation; the next turn follows it."""
    memories: dict[str, MemoryItem]
    """The Owner's saved notes (15.9.2), by id."""
    alerts: dict[str, Alert]
    trash: dict[str, TrashItem]
    obligations: dict[str, Obligation]
    records: dict[str, DomainRecord]
    """Every domain's register entries and filed documents, newest first."""
    rules: dict[str, Rule]
    checklist: dict[str, ChecklistItem]
    transactions: dict[str, list[SourceRow]]
    """This month's transactions by principal; every Finance figure is computed from them."""
    imports: dict[str, dict[str, StatementImport]]
    """Statement import rows by principal, then by id."""
    unmapped: dict[str, UnmappedAccount]
    accounts: accounts.AccountsState
    """Connections, voice profiles, workspaces, devices and passkeys (`fixtures/accounts.py`)."""
    sampled_at: datetime
    """When the simulated status aggregator last collected health and metrics."""
    live: bool = False
    """The installed Brain (`BRAIN_DATA=live`): no fixture data, only what real backends hold."""
    stopped: bool = False
    maintenance_running: bool = True
    samples: int = 0
    """How many health samples the simulated aggregator has taken; the figures move with it."""
    step_up_challenges: set[str] = field(default_factory=set)
    step_up_proofs: dict[str, datetime] = field(default_factory=dict)
    memory_paused: bool = False
    memory_forgotten: dict[str, tuple[MemoryItem, datetime]] = field(default_factory=dict)
    """Items forgotten in the last ten minutes, with when their undo runs out (15.9.7)."""
    trashed: dict[str, Any] = field(default_factory=dict)
    """What each trash item held when it was deleted, by trash id, for its restorer to put back
    (`engine_shell.send_to_trash`). The fixtures' items hold nothing."""
    ops: OpsState = field(default_factory=OpsState)
    """Pool mode, memory pressure, pins, drills, prunes and findings (`ops_state.py`)."""
    degraded_banners: Callable[[], list[str]] | None = None
    """The real degraded modes' banners, when Brain reads the operations daemon (Phase 8)."""
    prune_by_hand: bool = True
    """False while prune plans come from the scheduler, which has no step-up path yet (R-53)."""

    def setting(self, key: str) -> str:
        """The current value of a setting. Raises KeyError for an unknown key."""
        return self.settings[key].value

    def is_on(self, key: str) -> bool:
        """Whether a switch setting is on."""
        return self.setting(key) == "on"


class HasId(Protocol):
    """Anything with a string `id`; every fixture object the UI addresses by id."""

    @property
    def id(self) -> str:
        """The object's stable id."""
        ...


def by_id[T: HasId](items: list[T]) -> dict[str, T]:
    """Index fixture objects by their `id`, keeping fixture order."""
    return {item.id: item for item in items}


def build_world(bus: EventBus, clock: Clock = system_clock, *, live: bool = False) -> MockWorld:
    """Build a fresh world from the fixtures, with times relative to `clock()`.

    With `live`, the world holds no fixture data (decision 222): only the settings' defaults,
    which are the real registry, and empty collections that real backends fill as they arrive.
    """
    now = clock()
    if live:
        return empty_world(bus, clock, now)
    return MockWorld(
        bus=bus,
        clock=clock,
        approvals=by_id(gate.approvals(now)),
        decisions=by_id(gate.decisions(now)),
        settings={setting.key: setting for setting in settings.settings(now)},
        contacts=by_id(contacts.contacts()),
        household=by_id(contacts.household()),
        contact_history=contacts.history(now),
        tasks=by_id(work.live_tasks(now)),
        transcripts=work.transcripts(),
        threads=by_id(thread_fixtures.threads()),
        work_items=work.work_items(),
        ideas=by_id(work.ideas()),
        products=by_id(work.products()),
        employees=by_id(people.employees()),
        proposals=by_id(people.proposals()),
        cases=by_id(personal.cases()),
        changes=by_id(personal.recent_changes()),
        setup=by_id(personal.setup_steps()),
        jobs=by_id(ops.jobs()),
        fixes=by_id(ops.maintenance_batch()),
        chats={chat.ATLAS_THREAD: chat.atlas_history(now)},
        chat_heads={chat.ATLAS_THREAD: "M-2"},
        memories=by_id(memory.items(now)),
        alerts=by_id(shell.alerts(now)),
        trash=by_id(shell.trash(now)),
        obligations=by_id(records.obligations(now)),
        records=by_id(records.domain_records()),
        rules=by_id(records.rules()),
        checklist=by_id(records.checklist()),
        transactions={p: records.transactions(p) for p in records.PRINCIPALS},
        imports={p: by_id(rows) for p, rows in records.imports().items()},
        unmapped=by_id(records.unmapped_accounts()),
        accounts=accounts.accounts_state(now),
        sampled_at=now,
    )


def empty_world(bus: EventBus, clock: Clock, now: datetime) -> MockWorld:
    """The installed Brain's world: settings and nothing else (decision 222)."""
    return MockWorld(
        bus=bus,
        clock=clock,
        approvals={},
        decisions={},
        settings={setting.key: setting for setting in settings.settings(now)},
        contacts={},
        household={},
        contact_history={},
        tasks={},
        transcripts={},
        threads={},
        work_items=[],
        ideas={},
        products={},
        employees={},
        proposals={},
        cases={},
        changes={},
        setup={},
        jobs={},
        fixes={},
        chats={},
        chat_heads={},
        memories={},
        alerts={},
        trash={},
        obligations={},
        records={},
        rules={},
        checklist={},
        transactions={p: [] for p in records.PRINCIPALS},
        imports={p: {} for p in records.PRINCIPALS},
        unmapped={},
        accounts=accounts.AccountsState(
            connections={},
            voices={},
            workspaces={},
            devices={},
            passkeys={},
            totp="Not set up: TOTP is only for Discord, which is deferred",
            recovery="Recovery codes arrive with Phase 6",
        ),
        sampled_at=now,
        live=True,
        maintenance_running=False,
    )
