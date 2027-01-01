"""The four services Brain depends on, as typed interfaces.

Each protocol mirrors one real interface in spec 6.2:

- `ApprovalGate`: the gate on 127.0.0.1:8404. Approvals, critical decisions, settings, the kill
  switch, the contact allowlist, service restarts and passkey step-up.
- `PipelineEngine`: the engine on 127.0.0.1:8407. Owner commands and the read endpoints for tasks,
  work, the directory, personal records, Setup, the schedule and maintenance.
- `StatusAggregator`: Brain's own aggregator of every service's `GET /health` and `GET /metrics`,
  the watchdog's status file and the audit query socket (spec 7.3).
- `LeadChat`: the pipeline engine's chat endpoints on 127.0.0.1:8407, which run each turn in the
  thread's lead session (spec 6.2, 15.8.8, decision 103).

Only mocks implement them today (`control_center.backends.mock`). They exist as protocols rather
than as the mocks' concrete types because each one gets a second, real implementation in the build
phase that delivers its service (spec 24.1), and the routes must not change when it does.

Arguments named `step_up` carry a proof from `ApprovalGate.verify_step_up`, or None. The gate, not
Brain, decides whether an action needs one, and raises `StepUpRequiredError` when it is missing.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from control_center.contract.accounts import (
    AuditExport,
    AuditRange,
    ConnectionResult,
    ConnectionsOverview,
    ExportScope,
    ExportStarted,
    NewPasskey,
    NewVoiceProfile,
    Passkey,
    PasskeyOptions,
    RecoveryCodes,
    SecurityOverview,
    SecurityResult,
    SettingImpact,
    SettingOutcomes,
    TotpReset,
    VoiceOverview,
    VoicePreview,
    VoiceProfile,
    Workspace,
)
from control_center.contract.common import Metric, Principal
from control_center.contract.finder import ModelFinder
from control_center.contract.gate import (
    Approval,
    ApprovalDecision,
    BatchToggle,
    CriticalDecision,
    DraftEdit,
    PlatformState,
    Setting,
    SettingsIndex,
    StepUpChallenge,
    StepUpProof,
)
from control_center.contract.ideas import IdeaList, IdeaView
from control_center.contract.local_queue import LocalQueueOverview, QueueDecisions, QueueRun
from control_center.contract.media import MediaPage, PictureRequest
from control_center.contract.memory import MemoryKind, MemoryOverview
from control_center.contract.people import (
    Contact,
    ContactDetail,
    ContactDraft,
    ContactMerge,
    ContactRemoved,
    ContactsOverview,
    HouseholdMember,
    PrincipalDraft,
    PrincipalMapping,
    PrincipalRemove,
    TrustChange,
)
from control_center.contract.personal import (
    Case,
    CaseAction,
    DomainDetail,
    FinanceOverview,
    PersonalOverview,
    SetupAction,
    SetupStep,
)
from control_center.contract.personas import PersonaDetail, PersonasOverview
from control_center.contract.recap import FinanceRecap, FinanceRecaps
from control_center.contract.records import (
    CaseCreate,
    ChecklistItem,
    DocumentUpload,
    DomainRecord,
    FigureSources,
    FinanceClose,
    FinanceCloses,
    Obligation,
    ObligationCreate,
    RecordCreate,
    RecordEdit,
    Rule,
    RuleEdit,
    StatementImported,
    StatementImportRequest,
)
from control_center.contract.release import UpdateChallenge, UpdatesOverview
from control_center.contract.requests import RequestList, RequestView
from control_center.contract.shell import (
    ArkDriveStarted,
    DocChangeRequested,
    DocPage,
    GuideAnswer,
    GuidePage,
    GuideQuestion,
    LibraryAnswer,
    LibraryOverview,
    LibrarySearchResults,
    OfflinePack,
    TrashItem,
    TrashOverview,
)
from control_center.contract.speech import (
    Dictation,
    SpeakRequest,
    SpeechOverview,
    SpokenReply,
    Transcript,
)
from control_center.contract.status import (
    BackupsOverview,
    DocsOverview,
    Finding,
    MaintenanceOverview,
    MetricCatalog,
    ModelsOverview,
    PoolMode,
    PruneDone,
    ScheduleOverview,
    ServiceLog,
    ServicesOverview,
    SpendOverview,
    SystemOverview,
)
from control_center.contract.today import (
    AgendaItem,
    Alert,
    AlertAction,
    ChatThread,
    SearchResults,
    Tile,
)
from control_center.contract.vault import (
    AreaDetail,
    AreasOverview,
    CaptureRequest,
    CaptureResult,
    FileCaptureRequest,
    FileCaptureResult,
    JobStart,
    JobStarted,
    NoteHits,
    NoteView,
    RecentFolder,
    RecentNotes,
    VaultClass,
    VaultToday,
)
from control_center.contract.work import (
    Directory,
    Idea,
    IdeaDraft,
    Intervention,
    LifecycleProposal,
    LiveTask,
    Priority,
    ProposalDecision,
    RoleSuggestion,
    TaskDetail,
    Thread,
    ThreadsOverview,
    WorkBoard,
    WorkItem,
    WorkItemDetail,
)
from control_center.events import EventBus


class ApprovalGate(Protocol):
    """The single authority for every approval, control and setting (spec C8)."""

    def platform_state(self) -> PlatformState:
        """Global states (stop-all, away, quiet hours, degraded modes) and navigation badges."""
        ...

    def list_approvals(self) -> list[Approval]:
        """Every approval card, pending ones first."""
        ...

    def decide(self, approval_id: str, decision: ApprovalDecision, step_up: str | None) -> Approval:
        """Approve or deny a card; may raise step-up, conflict or not-found errors."""
        ...

    def undo_decision(self, approval_id: str) -> Approval:
        """Take back a decision while the gate is still holding its action."""
        ...

    def list_decisions(self) -> list[CriticalDecision]:
        """Every critical decision record, open ones first."""
        ...

    def acknowledge(self, decision_id: str) -> CriticalDecision:
        """Acknowledge a critical decision. It takes effect as its record says."""
        ...

    def veto(self, decision_id: str, reason: str | None) -> CriticalDecision:
        """Veto a critical decision: cancel it if it is waiting, revert it if it is in effect."""
        ...

    def reopen(self, decision_id: str) -> CriticalDecision:
        """Undo an acknowledgement or a veto while the decision's veto window is still open."""
        ...

    def settings(self) -> SettingsIndex:
        """Every setting with its history, and the hard limits."""
        ...

    def change_setting(self, key: str, value: str, step_up: str | None) -> Setting:
        """Change a setting. Loosening needs a step-up; values past a hard limit are refused."""
        ...

    def revert_setting(self, key: str, step_up: str | None) -> Setting:
        """Return a setting to its previous value, with the same step-up rule as a change."""
        ...

    def stop_all(self) -> PlatformState:
        """Kill switch: stop every agent, pipeline and outbound message. Never needs a step-up."""
        ...

    def resume_all(self, step_up: str | None) -> PlatformState:
        """Resume after a stop. Always needs a step-up."""
        ...

    def contacts(self) -> ContactsOverview:
        """Household principals and outside contacts with their trust levels."""
        ...

    def contact_detail(self, contact_id: str) -> ContactDetail:
        """One contact with its history and the drafts and rules that mention it."""
        ...

    def add_contact(self, draft: ContactDraft, step_up: str | None) -> Contact:
        """Add a contact. Adding one already allowlisted needs a step-up."""
        ...

    def edit_contact(self, contact_id: str, draft: ContactDraft, step_up: str | None) -> Contact:
        """Change a contact's details. Giving it more trust needs a step-up."""
        ...

    def set_trust(self, contact_id: str, change: TrustChange, step_up: str | None) -> Contact:
        """Change a contact's trust. Allowlisting needs a step-up; removing does not."""
        ...

    def merge_contact(self, contact_id: str, merge: ContactMerge) -> Contact:
        """Fold a contact into another, which keeps its trust. The merged one goes to the trash."""
        ...

    def remove_contact(self, contact_id: str) -> ContactRemoved:
        """Send a contact to the 30-day trash."""
        ...

    def add_principal(self, draft: PrincipalDraft, step_up: str | None) -> HouseholdMember:
        """Add a household principal. Always needs a step-up."""
        ...

    def map_principal(
        self, principal_id: str, mapping: PrincipalMapping, step_up: str | None
    ) -> HouseholdMember:
        """Map accounts and calendars to a principal. Mapping anything new needs a step-up."""
        ...

    def remove_principal(
        self, principal_id: str, remove: PrincipalRemove, step_up: str | None
    ) -> HouseholdMember:
        """Start removing a principal, with seven days of undo. Needs a step-up."""
        ...

    def undo_remove_principal(self, principal_id: str) -> HouseholdMember:
        """Keep a principal whose removal hasn't become permanent."""
        ...

    def edit_draft(self, approval_id: str, edit: DraftEdit) -> Approval:
        """Replace a pending card's draft with the Owner's wording."""
        ...

    def toggle_batch_message(
        self, approval_id: str, message_id: str, toggle: BatchToggle
    ) -> Approval:
        """Tick or untick one message of a pending batch card."""
        ...

    def allow_recipient(self, approval_id: str, step_up: str | None) -> Approval:
        """Allowlist a card's recipient from the card itself. Needs a step-up."""
        ...

    def set_employee_enabled(self, employee_id: str, enabled: bool, step_up: str | None) -> None:
        """Enable (loosening, step-up) or disable (tightening) an employee."""
        ...

    def decide_proposal(self, proposal_id: str, decision: ProposalDecision) -> None:
        """Approve or decline one of Cadence's lifecycle proposals."""
        ...

    def restart_service(self, service_id: str, step_up: str | None) -> None:
        """Ask the watchdog, through a signed control record, to restart a service."""
        ...

    def request_restore(self, what: str, point: str, step_up: str | None) -> str:
        """Restore a file, folder or record into a side folder. Returns where it will appear."""
        ...

    def run_prune(self, plan_id: str, step_up: str | None) -> PruneDone:
        """Run the prune plan the Owner has seen, behind a step-up (spec 13.7)."""
        ...

    def alerts(self) -> list[Alert]:
        """Open alerts for Today; a snoozed one returns when its snooze ends."""
        ...

    def alert_action(self, alert_id: str, action: AlertAction) -> Alert:
        """Acknowledge or snooze an alert, or reopen it (the undo of either)."""
        ...

    def write_ark_drive(self, volume: str, step_up: str | None) -> ArkDriveStarted:
        """Write an Ark drive to an external volume (spec 12.8). Always needs a step-up."""
        ...

    def save_setup_secret(
        self, step_id: str, field_id: str, value: str, step_up: str | None
    ) -> SetupStep:
        """Save a Setup step's secret to the Keychain (spec 24.5). Always needs a step-up."""
        ...

    def create_step_up_challenge(self) -> StepUpChallenge:
        """Start a passkey step-up: the challenge, and WebAuthn options with the real gate."""
        ...

    def verify_step_up(self, challenge: str, assertion: str) -> StepUpProof:
        """Check a passkey assertion and return a short-lived proof for gated actions."""
        ...

    def connect(self, connection_id: str, step_up: str | None) -> ConnectionResult:
        """Connect an account or platform link (step-up)."""
        ...

    def disconnect(self, connection_id: str) -> ConnectionResult:
        """Disconnect at once."""
        ...

    def set_secret(self, connection_id: str, value: str, step_up: str | None) -> ConnectionResult:
        """Enter or rotate a provider secret (step-up). It is never shown again."""
        ...

    def remove_secret(self, connection_id: str) -> ConnectionResult:
        """Remove a stored secret at once."""
        ...

    def ask_permission(self, connection_id: str) -> ConnectionResult:
        """Show a macOS permission prompt again."""
        ...

    def test_connection(self, connection_id: str) -> ConnectionResult:
        """Check that a connection answers."""
        ...

    def add_voice_profile(self, new: NewVoiceProfile, step_up: str | None) -> VoiceProfile:
        """Add a stock voice, or a clone (step-up)."""
        ...

    def render_voice_profile(self, profile_id: str) -> VoiceProfile:
        """Render a profile's clips again."""
        ...

    def preview_voice_profile(self, profile_id: str) -> VoicePreview:
        """Play a profile's clips in Brain."""
        ...

    def delete_voice_profile(self, profile_id: str) -> None:
        """Delete a profile with its sample, clips and Twilio assets."""
        ...

    def stop_workspace(self, workspace_id: str) -> Workspace:
        """Stop one workspace at once."""
        ...

    def resume_workspace(self, workspace_id: str, step_up: str | None) -> Workspace:
        """Resume a stopped workspace (step-up)."""
        ...

    def sign_out_device(self, device_id: str) -> SecurityResult:
        """End a device's session at once."""
        ...

    def passkey_options(self) -> PasskeyOptions:
        """Options for registering a passkey, and whether the desk code is needed."""
        ...

    def add_passkey(self, new: NewPasskey, step_up: str | None) -> Passkey:
        """Register a passkey: a step-up, or the desk code for the first one."""
        ...

    def remove_passkey(self, passkey_id: str, step_up: str | None) -> SecurityResult:
        """Remove a passkey (step-up); the last one only at the desk."""
        ...

    def reset_totp(self, step_up: str | None) -> TotpReset:
        """Replace the Discord authenticator secret (step-up)."""
        ...

    def regenerate_recovery_codes(self, step_up: str | None) -> RecoveryCodes:
        """Issue new recovery codes (step-up)."""
        ...

    def export_audit(self, audit_range: AuditRange, words: str) -> AuditExport:
        """A filtered range of the masked audit log."""
        ...

    def export_data(self, scope: ExportScope, step_up: str | None) -> ExportStarted:
        """Export all data or one principal's (step-up)."""
        ...


class PipelineEngine(Protocol):
    """Owner commands and the engine's read endpoints (spec C3, C4)."""

    def live_tasks(self) -> list[LiveTask]:
        """Every open session with its state (spec 15.8.2), running ones first."""
        ...

    def threads(self) -> ThreadsOverview:
        """Open threads in the state order of spec 15.8.3, then the recently resolved."""
        ...

    def resolve_thread(self, thread_id: str) -> Thread:
        """Resolve a thread and end its sessions. Refused while it waits on the Owner."""
        ...

    def reopen_thread(self, thread_id: str) -> Thread:
        """Reopen a resolved thread; the undo of resolving."""
        ...

    def task_detail(self, task_id: str) -> TaskDetail:
        """One task with its stage rail and transcript so far."""
        ...

    def intervene(self, task_id: str, intervention: Intervention) -> TaskDetail:
        """Note, pause, resume, redirect or stop a task (spec 7.10)."""
        ...

    def work_board(self) -> WorkBoard:
        """Threads, work items, ideas, review requests and products, with WIP counted."""
        ...

    def submit_idea(self, draft: IdeaDraft) -> Idea:
        """Capture a new idea and open its thread with the Ideation Lead (spec 16.1)."""
        ...

    def edit_idea(self, idea_id: str, draft: IdeaDraft) -> Idea:
        """Change an idea's title or description; refused once it is withdrawn."""
        ...

    def withdraw_idea(self, idea_id: str) -> Idea:
        """Withdraw an idea; its thread resolves and its sessions end."""
        ...

    def reopen_idea(self, idea_id: str) -> Idea:
        """Reopen a withdrawn idea; the undo of withdrawing."""
        ...

    def set_idea_paused(self, idea_id: str, paused: bool) -> Idea:
        """Pause or resume an idea's analysis (spec 7.10)."""
        ...

    def set_idea_priority(self, idea_id: str, priority: Priority) -> Idea:
        """Move an idea up or down the ideas board."""
        ...

    def set_item_paused(self, item_id: str, paused: bool) -> WorkItem:
        """Pause or resume a work item; its sessions hold at the next step boundary."""
        ...

    def set_item_priority(self, item_id: str, priority: Priority) -> WorkItem:
        """Move a work item up or down its pipeline's queue."""
        ...

    def item_detail(self, item_id: str) -> WorkItemDetail:
        """A work item's page: stage history, gates, its review's diff and its transcripts."""
        ...

    def retire_product(self, product_id: str) -> WorkItem:
        """Open a released product's retirement work item and its approval card (spec 17.21)."""
        ...

    def move_thread(self, thread_id: str, lead_id: str) -> Thread:
        """Move a misrouted thread to another lead (spec 15.8.5)."""
        ...

    def suggest_role(self, suggestion: RoleSuggestion) -> LifecycleProposal:
        """Turn the Owner's suggested role into a lifecycle proposal (spec 7.2, 14.7)."""
        ...

    def directory(self) -> Directory:
        """Every employee, with its status rolled up from sessions, and open proposals."""
        ...

    def agenda(self) -> list[AgendaItem]:
        """Today's agenda across every principal."""
        ...

    def personal(self) -> PersonalOverview:
        """Cases due soon, domains and recent automatic changes."""
        ...

    def case_action(self, case_id: str, action: CaseAction) -> Case:
        """Mark a case done, snooze it, or reopen it."""
        ...

    def undo_change(self, change_id: str) -> PersonalOverview:
        """Undo a recent automatic change."""
        ...

    def finance(self, principal: Principal, step_up: str | None = None) -> FinanceOverview:
        """Budget, net worth and statement imports for one principal (step-up: decision 252)."""
        ...

    def create_case(self, body: CaseCreate) -> Case:
        """Add a case (spec 20.3)."""
        ...

    def reassign_case(self, case_id: str, employee_name: str) -> Case:
        """Hand a case to the Owner or another employee."""
        ...

    def add_case_note(self, case_id: str, text: str) -> Case:
        """Add a note to a case."""
        ...

    def create_obligation(self, body: ObligationCreate) -> Obligation:
        """Add a date obligation."""
        ...

    def set_checklist(self, item_id: str, done: bool) -> ChecklistItem:
        """Tick or untick an onboarding checklist step."""
        ...

    def domain_detail(self, domain_id: str) -> DomainDetail:
        """One domain's records and documents."""
        ...

    def add_record(self, domain_id: str, body: RecordCreate) -> DomainRecord:
        """Add a register entry to a domain."""
        ...

    def upload_document(self, domain_id: str, body: DocumentUpload) -> DomainRecord:
        """File an uploaded document into a domain."""
        ...

    def edit_record(self, record_id: str, body: RecordEdit) -> DomainRecord:
        """Rename a record or change its details."""
        ...

    def delete_record(self, record_id: str) -> TrashItem:
        """Move a record or document to the 30-day trash."""
        ...

    def edit_rule(self, rule_id: str, body: RuleEdit) -> Rule:
        """Change a routing or category rule."""
        ...

    def delete_rule(self, rule_id: str) -> TrashItem:
        """Move a rule to the 30-day trash."""
        ...

    def figure_sources(
        self, principal: Principal, figure_id: str, step_up: str | None = None
    ) -> FigureSources:
        """The rows behind one Finance figure."""
        ...

    def finance_closes(self, principal: Principal, step_up: str | None = None) -> FinanceCloses:
        """The months with a filed close, newest first."""
        ...

    def finance_close(
        self, principal: Principal, month: str, step_up: str | None = None
    ) -> FinanceClose:
        """One filed close; `NotFoundError` when that month has none."""
        ...

    def finance_recaps(self, principal: Principal, step_up: str | None = None) -> FinanceRecaps:
        """The months with a recap, newest first."""
        ...

    def finance_recap(
        self, principal: Principal, month: str, step_up: str | None = None
    ) -> FinanceRecap:
        """One month's recap; `NotFoundError` when that month has none."""
        ...

    def import_statement(
        self, principal: Principal, body: StatementImportRequest, step_up: str | None = None
    ) -> StatementImported:
        """Import a statement export for one account; needs a fresh passkey proof."""
        ...

    def interview_answer(self, step_id: str, text: str) -> SetupStep:
        """Answer Atlas's current profile interview question."""
        ...

    def interview_confirm(self, step_id: str) -> SetupStep:
        """Save the facts the profile interview proposed."""
        ...

    def interview_restart(self, step_id: str) -> SetupStep:
        """Start the profile interview over."""
        ...

    def setup_steps(self) -> list[SetupStep]:
        """Every Owner input from the register as a step card."""
        ...

    def setup_action(self, step_id: str, action: SetupAction) -> SetupStep:
        """Start, defer, resume or redo a Setup step."""
        ...

    def schedule(self) -> ScheduleOverview:
        """Jobs, the maintenance lock and quiet hours."""
        ...

    def set_job_paused(self, job_id: str, paused: bool) -> ScheduleOverview:
        """Pause or resume one job."""
        ...

    def run_job(self, job_id: str) -> ScheduleOverview:
        """Run one job now, if the maintenance lock allows it."""
        ...

    def maintenance(self) -> MaintenanceOverview:
        """Pipeline C's state, last batch and findings."""
        ...

    def set_maintenance_running(self, running: bool) -> MaintenanceOverview:
        """Pause or resume Pipeline C."""
        ...

    def toggle_fix_reverted(self, fix_id: str) -> MaintenanceOverview:
        """Revert a merged maintenance fix, or undo that revert."""
        ...

    def docs(self) -> DocsOverview:
        """Documentation by area with review status."""
        ...

    def set_pool_mode(self, mode: PoolMode) -> None:
        """Put the model pool in another mode (spec 8.3)."""
        ...

    def end_pool_mode(self) -> None:
        """End image or video mode; the pool returns to mode L."""
        ...

    def run_health_check(self) -> None:
        """Check services, the audit chain, drives and the network now."""
        ...

    def pressure_drill(self) -> None:
        """Step memory pressure to its next level, as a resilience drill (spec 7.17)."""
        ...

    def pin_family(self, family: str, pinned: bool) -> None:
        """Pin a family's model through re-selection, or unpin it."""
        ...

    def run_selection(self) -> None:
        """Queue a selector run for the next window (spec 8.6)."""
        ...

    def service_log(self, service_id: str) -> ServiceLog:
        """A service's full masked log, newest first."""
        ...

    def set_job_time(self, job_id: str, time: str) -> ScheduleOverview:
        """Move a job to another start time."""
        ...

    def run_restore_drill(self) -> None:
        """Restore into a scratch folder and verify it (spec 13.5)."""
        ...

    def make_prune_plan(self) -> None:
        """Work out what a prune would remove, removing nothing."""
        ...

    def discard_prune_plan(self) -> None:
        """Put the prune plan away."""
        ...

    def wont_fix(self, finding_id: str, reason: str) -> Finding:
        """Close a maintenance finding as won't-fix, with the reason."""
        ...

    def reopen_finding(self, finding_id: str) -> Finding:
        """Reopen a won't-fix finding."""
        ...

    def metrics(self, page: str) -> MetricCatalog:
        """The metric catalog with 7- and 30-day trends for a page (spec 7.18)."""
        ...

    def search(self, query: str) -> SearchResults:
        """Search cases, documents, contacts, employees and audit events."""
        ...

    def guide_ask(self, question: GuideQuestion, facts: GuidePage | None = None) -> GuideAnswer:
        """Wayfinder's read-only answer about the page on screen (spec 14.8).

        `facts` is what is true about the page now.
        """
        ...

    def doc_page(self, doc_id: str) -> DocPage:
        """One document, rendered for the Docs reader."""
        ...

    def request_doc_change(self, doc_id: str, text: str) -> DocChangeRequested:
        """Turn a change request on a document into a work item."""
        ...

    def trash(self) -> TrashOverview:
        """Everything deleted in the last 30 days (spec 7.16, rule 11)."""
        ...

    def restore_from_trash(self, item_id: str) -> TrashItem:
        """Put a deleted item back on its home page."""
        ...

    def purge_from_trash(self, item_id: str) -> None:
        """Delete an item for good. It can't be undone."""
        ...

    def offline_pack(self) -> OfflinePack:
        """The offline pack for the phone, while it is on (spec 7.7)."""
        ...

    def library(self) -> LibraryOverview:
        """The offline library's page, while it is on (spec 12.8)."""
        ...

    def library_search(self, query: str) -> LibrarySearchResults:
        """Search the library's quick cards and pages."""
        ...

    def library_ask(self, question: str) -> LibraryAnswer:
        """Ask the librarian, under Ark's safety rules."""
        ...

    def setting_impact(self, key: str, value: str) -> SettingImpact:
        """The impact card for a proposed setting change (spec 7.18)."""
        ...

    def setting_outcomes(self, key: str) -> SettingOutcomes:
        """Predicted versus actual for a setting's latest change (spec 7.18)."""
        ...


class StatusAggregator(Protocol):
    """Health, metrics and read-only platform views (spec 7.3)."""

    def sampled_at(self) -> datetime:
        """When health and metrics were last collected. Tiles show this so they can go stale."""
        ...

    def subsystem_tiles(self, spend: SpendOverview) -> list[Tile]:
        """One tile per subsystem for Today (spec 7.2), each stamped with its sample time.

        Takes the Spend page's data, which Today also shows, so it is gathered once.
        """
        ...

    def health_metrics(self) -> list[Metric]:
        """Today's "How it's running" figures (a selection from 7.18), as live samples."""
        ...

    def system(self) -> SystemOverview:
        """Machine, memory zones, pressure and hardware signals."""
        ...

    def services(self) -> ServicesOverview:
        """Every service with its health and masked log lines."""
        ...

    def models(self) -> ModelsOverview:
        """Family assignments, pool mode and the independent-reviewer preview."""
        ...

    def spend(self) -> SpendOverview:
        """The ledger and the optional paid features."""
        ...

    def security(self) -> SecurityOverview:
        """Kill switch, flags, sign-in methods and masked audit lines."""
        ...

    def backups(self) -> BackupsOverview:
        """Backup mode, targets, restore drill and retention."""
        ...

    def connections(self) -> ConnectionsOverview:
        """Accounts, Mac permissions, platform links and paid providers."""
        ...

    def voice(self) -> VoiceOverview:
        """Voice profiles for approval calls."""
        ...


class LeadChat(Protocol):
    """Web chat with the leads, through the pipeline engine's chat endpoints (spec 6.2)."""

    def thread(self, lead_id: str, thread_id: str | None = None) -> ChatThread:
        """The lead, its threads, and the messages of the thread picked (none for a new chat)."""
        ...

    def send(
        self, lead_id: str, text: str, thread_id: str | None = None, temporary: bool = False
    ) -> ChatThread:
        """Send the Owner's message, starting a thread (temporary if asked) if none is given."""
        ...

    def keep(self, lead_id: str, thread_id: str) -> ChatThread:
        """Turn a temporary chat into a normal thread (spec 15.9.6)."""
        ...

    def set_learning(self, lead_id: str, thread_id: str, learning: bool) -> ChatThread:
        """Turn "Don't learn from this chat" off or on."""
        ...

    def edit(self, lead_id: str, thread_id: str, message_id: str, text: str) -> ChatThread:
        """Re-run the turn from an edited Owner message as a new branch (spec 15.9.8)."""
        ...

    def regenerate(self, lead_id: str, thread_id: str, message_id: str) -> ChatThread:
        """Write a lead's reply again as a new branch."""
        ...

    def switch(self, lead_id: str, thread_id: str, message_id: str) -> ChatThread:
        """Show the branch that runs through a message; the next turn continues it."""
        ...

    def branch(self, lead_id: str, thread_id: str, message_id: str) -> ChatThread:
        """Start a new conversation thread from the branch on show, up to a message."""
        ...

    def stop(self, lead_id: str, thread_id: str) -> ChatThread:
        """End the reply being written at once."""
        ...

    def remember(self, lead_id: str, thread_id: str, message_id: str) -> ChatThread:
        """Save one of the Owner's messages to memory: the Remember action (spec 15.9.3)."""
        ...

    def save_for_after(self, lead_id: str, thread_id: str, message_id: str) -> ChatThread:
        """Let the lead finish what it was doing, then answer this message (decision 270)."""
        ...

    def send_later(self, lead_id: str, thread_id: str, later_id: str) -> ChatThread:
        """Send a message that was saved for after now."""
        ...

    def drop_later(self, lead_id: str, thread_id: str, later_id: str) -> ChatThread:
        """Remove a message that was saved for after, unsent."""
        ...

    def rename(self, lead_id: str, thread_id: str, title: str) -> ChatThread:
        """Give a chat another name."""
        ...

    def pin(self, lead_id: str, thread_id: str, pinned: bool) -> ChatThread:
        """Keep a chat at the top of the list, or stop."""
        ...

    def archive(self, lead_id: str, thread_id: str) -> ChatThread:
        """Hide a chat from the list until it is put back."""
        ...

    def put_back(self, lead_id: str, thread_id: str) -> ChatThread:
        """Return an archived or deleted chat to the list."""
        ...

    def delete(self, lead_id: str, thread_id: str) -> ChatThread:
        """Delete a chat; it can be put back for 30 days."""
        ...

    def purge(self, lead_id: str, thread_id: str) -> ChatThread:
        """Delete an already deleted chat for good."""
        ...

    def sweep(self) -> bool:
        """Delete for good the chats whose time is up; whether there were any (decision 272)."""
        ...


class ChatMemory(Protocol):
    """The Owner's saved notes and the Memory view (spec 15.9.7)."""

    def overview(self) -> MemoryOverview:
        """Every item, whether memory is paused, and the forgets that can still be undone."""
        ...

    def add(self, text: str, kind: MemoryKind = "avoid") -> MemoryOverview:
        """Add a note in the view, most often "don't bring this up"."""
        ...

    def edit(self, item_id: str, text: str | None, pinned: bool | None) -> MemoryOverview:
        """Change an item's text, or pin or unpin it."""
        ...

    def forget(self, item_id: str) -> MemoryOverview:
        """Forget an item; it can be brought back for ten minutes."""
        ...

    def restore(self, item_id: str) -> MemoryOverview:
        """Undo a forget while it can still be undone."""
        ...

    def confirm(self, item_id: str) -> MemoryOverview:
        """Confirm a proposed item."""
        ...

    def dismiss(self, item_id: str) -> MemoryOverview:
        """Turn down a proposed item."""
        ...

    def set_paused(self, paused: bool) -> MemoryOverview:
        """Pause or resume memory."""
        ...


class Releases(Protocol):
    """Platform updates: what is waiting on `main`, and installing it with a passkey (C18)."""

    def overview(self) -> UpdatesOverview:
        """The installed release, the waiting update, and the latest install's progress."""
        ...

    def challenge(self, commit: str) -> UpdateChallenge:
        """A passkey challenge that approves installing exactly `commit`."""
        ...

    def install(self, commit: str, assertion: str) -> UpdatesOverview:
        """Hand the passkey's answer to the gate, which signs the install for the applier."""
        ...

    def fingerprint(self) -> str:
        """Changes whenever `overview` would; Brain polls it to publish `changed: updates`."""
        ...


class LocalQueue(Protocol):
    """The local coding agents' task queue, read-only (decision 230)."""

    def overview(self) -> LocalQueueOverview:
        """What each task is doing, the latest events and the review lists."""
        ...

    def fingerprint(self) -> str:
        """Changes whenever `overview` or a `run` would; Brain polls it to publish the change."""
        ...

    def run(self, task_id: str, attempt: int) -> QueueRun | None:
        """One attempt's step timeline (decision 257), or None when it is not exported."""
        ...

    def decisions(self) -> QueueDecisions:
        """The newest stated reasons across recent jobs' timelines (decision 258)."""
        ...


class Personas(Protocol):
    """The persona files, read-only (spec v2 section 6, decision 258)."""

    def overview(self) -> PersonasOverview:
        """Every persona, and every file the loader refused."""
        ...

    def get(self, persona_id: str) -> PersonaDetail:
        """One persona with its prompt; `NotFoundError` when there is none or it is refused."""
        ...


class Vault(Protocol):
    """The Markdown vault through the ``aivault`` service (spec v2 7.1): rollups, notes, Capture."""

    def areas(self) -> AreasOverview:
        """Every area with notes, sorted by name, with its rollup counts."""
        ...

    def area(self, slug: str, proof: str | None = None) -> AreaDetail:
        """One area's rollup lists; `NotFoundError` for an area with no notes.

        A restricted area answers `StepUpRequiredError` unless `proof` (the Owner's passkey
        proof from ``X-Step-Up``) opens a few minutes' view grant, or one is already open.
        """
        ...

    def note(self, cls: VaultClass, rel: str, proof: str | None = None) -> NoteView:
        """One note, read-only; `NotFoundError` if missing; restricted needs the step-up."""
        ...

    def today(self) -> VaultToday:
        """Overdue, due-soon and waiting items across the areas Brain may show."""
        ...

    def search(self, query: str) -> NoteHits:
        """Public and internal notes that hold every word of `query`."""
        ...

    def capture(self, request: CaptureRequest) -> CaptureResult:
        """Write a new note under ``<cls>/captures/``; `RefusedError` for an unknown area."""
        ...

    def recent(self, folder: RecentFolder) -> RecentNotes:
        """The newest notes in the captures or drafts folder, newest first."""
        ...

    def file_capture(self, request: FileCaptureRequest) -> FileCaptureResult:
        """Move one capture to its place in the same class; `RefusedError` says why not."""
        ...

    def fingerprint(self) -> str:
        """Changes whenever `areas` would; Brain polls it to publish `changed: vault`."""
        ...


class VaultJobs(Protocol):
    """Starting a draft, summary or triage job on the Owner's notes (spec v2 8.1 and 9)."""

    def start(self, request: JobStart, areas: list[tuple[str, str]]) -> JobStarted:
        """Hand one job to the local queue; `RefusedError` or `ConflictError` says why not."""
        ...


class Ideas(Protocol):
    """The idea chat (spec v2 §14): one conversation per idea, from questions to a request.

    `NotFoundError` for an unknown idea; `ConflictError` for an action the idea's state doesn't
    allow (answering a framed idea, confirming twice); `RefusedError` for a planner reply that
    can't be read (the idea is left as it was).
    """

    def start(self, text: str) -> IdeaView:
        """Open a conversation and return it with the planner's first questions."""
        ...

    def get(self, idea_id: str) -> IdeaView:
        """One conversation."""
        ...

    def answer(self, idea_id: str, text: str) -> IdeaView:
        """Add the Owner's answer; ask again, or frame after the last round or on "frame it"."""
        ...

    def frame(self, idea_id: str) -> IdeaView:
        """Frame the idea now and save its note."""
        ...

    def confirm(self, idea_id: str) -> IdeaView:
        """Write the factory request for a framed idea."""
        ...

    def recent(self) -> IdeaList:
        """The newest `IDEAS_SHOWN` conversations, newest first."""
        ...

    def revise(self, idea_id: str, text: str) -> IdeaView:
        """Frame a framed idea again with the Owner's change; the change joins the turns."""
        ...

    def check(self, idea_id: str) -> IdeaView:
        """Look up what exists of a framed idea; nothing found joins the plan."""
        ...


class Speech(Protocol):
    """Speaking to Atlas and hearing replies (spec v2 14), on this Mac only.

    `ConflictError` when a part isn't set up, is busy or doesn't answer. A transcript is text for
    the message box: it is never sent by itself and never approves anything.
    """

    def overview(self) -> SpeechOverview:
        """What answers right now, and how long the last ones took."""
        ...

    def transcribe(self, body: Dictation) -> Transcript:
        """The words of a recording."""
        ...

    def speak(self, body: SpeakRequest) -> SpokenReply:
        """One piece of a reply as sound; `NotFoundError` past the last piece."""
        ...


class Media(Protocol):
    """Pictures made on this Mac (spec v2 5.1): the queue, the results and what the Owner does.

    `NotFoundError` for an unknown picture; `ConflictError` for an action its state doesn't allow
    and when the image service doesn't answer. Nothing here waits for a picture to be made.
    """

    def page(self) -> MediaPage:
        """The whole page; an image service that doesn't answer is `available=False`."""
        ...

    def make(self, request: PictureRequest) -> None:
        """Queue a picture; `ConflictError` when the queue is full."""
        ...

    def cancel(self, picture_id: str) -> None:
        """Take a waiting picture out of the queue."""
        ...

    def file(self, picture_id: str) -> bytes:
        """The PNG of a finished picture that isn't deleted."""
        ...

    def delete(self, picture_id: str) -> None:
        """Move a finished or failed picture to Recently deleted."""
        ...

    def restore(self, picture_id: str) -> None:
        """Put a deleted picture back."""
        ...


class Finder(Protocol):
    """What the last test run of other models found (spec 8.6). It reads; it changes nothing."""

    def latest(self) -> ModelFinder:
        """The last run, or `available=False` with the reason."""
        ...


class Requests(Protocol):
    """What the local queue made of each confirmed idea, and the Owner's say on it (spec v2 §9.3).

    `NotFoundError` for a request the queue doesn't report; `ConflictError` when its state doesn't
    allow the action, the digest isn't that of the requirements now shown, or the queue can't be
    reached.
    """

    def overview(self) -> RequestList:
        """Every reported request, the latest change first, or why there is none."""
        ...

    def get(self, request_id: str) -> RequestView:
        """One request with its requirements and their digest."""
        ...

    def approve(self, request_id: str, digest: str) -> None:
        """Hand the queue the approval of the requirements with this digest."""
        ...

    def cancel(self, request_id: str) -> None:
        """Tell the queue to stop work on this request."""
        ...


@dataclass(frozen=True)
class Backends:
    """The services every route can reach, plus the event bus they publish to."""

    gate: ApprovalGate
    engine: PipelineEngine
    status: StatusAggregator
    chat: LeadChat
    memory: ChatMemory
    releases: Releases
    bus: EventBus
    local_queue: LocalQueue
    personas: Personas
    vault: Vault
    ideas: Ideas
    requests: Requests
    vault_jobs: VaultJobs
    media: Media
    finder: Finder
    speech: Speech
