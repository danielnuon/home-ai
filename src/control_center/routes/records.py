"""Personal records, finance sources and uploads, and Setup's secret form and interview."""

from fastapi import APIRouter

from control_center.contract.common import Principal
from control_center.contract.personal import Case, DomainDetail, SetupStep
from control_center.contract.recap import FinanceRecap, FinanceRecaps
from control_center.contract.records import (
    CaseCreate,
    CaseNoteCreate,
    CaseReassign,
    ChecklistChange,
    ChecklistItem,
    DocumentUpload,
    DomainRecord,
    FigureSources,
    FinanceClose,
    FinanceCloses,
    InterviewAnswer,
    Obligation,
    ObligationCreate,
    RecordCreate,
    RecordEdit,
    Rule,
    RuleEdit,
    SecretEntry,
    StatementImported,
    StatementImportRequest,
)
from control_center.contract.shell import TrashItem
from control_center.routes import BackendsDep, StepUp

router = APIRouter()


@router.post("/cases")
def create_case(body: CaseCreate, backends: BackendsDep) -> Case:
    """Add a case."""
    return backends.engine.create_case(body)


@router.post("/cases/{case_id}/reassign")
def reassign_case(case_id: str, body: CaseReassign, backends: BackendsDep) -> Case:
    """Hand a case to someone else."""
    return backends.engine.reassign_case(case_id, body.employee_name)


@router.post("/cases/{case_id}/notes")
def add_case_note(case_id: str, body: CaseNoteCreate, backends: BackendsDep) -> Case:
    """Add a note to a case."""
    return backends.engine.add_case_note(case_id, body.text)


@router.post("/obligations")
def create_obligation(body: ObligationCreate, backends: BackendsDep) -> Obligation:
    """Add a date obligation."""
    return backends.engine.create_obligation(body)


@router.put("/checklist/{item_id}")
def set_checklist(item_id: str, body: ChecklistChange, backends: BackendsDep) -> ChecklistItem:
    """Tick or untick an onboarding checklist step."""
    return backends.engine.set_checklist(item_id, body.done)


@router.get("/domains/{domain_id}")
def domain_detail(domain_id: str, backends: BackendsDep) -> DomainDetail:
    """One domain's records and documents."""
    return backends.engine.domain_detail(domain_id)


@router.post("/domains/{domain_id}/records")
def add_record(domain_id: str, body: RecordCreate, backends: BackendsDep) -> DomainRecord:
    """Add a register entry."""
    return backends.engine.add_record(domain_id, body)


@router.post("/domains/{domain_id}/documents")
def upload_document(domain_id: str, body: DocumentUpload, backends: BackendsDep) -> DomainRecord:
    """File a document."""
    return backends.engine.upload_document(domain_id, body)


@router.put("/records/{record_id}")
def edit_record(record_id: str, body: RecordEdit, backends: BackendsDep) -> DomainRecord:
    """Change a record or document."""
    return backends.engine.edit_record(record_id, body)


@router.delete("/records/{record_id}")
def delete_record(record_id: str, backends: BackendsDep) -> TrashItem:
    """Move a record or document to the trash."""
    return backends.engine.delete_record(record_id)


@router.put("/rules/{rule_id}")
def edit_rule(rule_id: str, body: RuleEdit, backends: BackendsDep) -> Rule:
    """Change a rule."""
    return backends.engine.edit_rule(rule_id, body)


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: str, backends: BackendsDep) -> TrashItem:
    """Move a rule to the trash."""
    return backends.engine.delete_rule(rule_id)


@router.get("/finance/{principal}/sources/{figure_id}")
def figure_sources(
    principal: Principal, figure_id: str, backends: BackendsDep, step_up: StepUp = None
) -> FigureSources:
    """The rows behind one figure."""
    return backends.engine.figure_sources(principal, figure_id, step_up)


@router.get("/finance/{principal}/closes")
def finance_closes(
    principal: Principal, backends: BackendsDep, step_up: StepUp = None
) -> FinanceCloses:
    """The months with a filed monthly close."""
    return backends.engine.finance_closes(principal, step_up)


@router.get("/finance/{principal}/closes/{month}")
def finance_close(
    principal: Principal, month: str, backends: BackendsDep, step_up: StepUp = None
) -> FinanceClose:
    """One filed monthly close."""
    return backends.engine.finance_close(principal, month, step_up)


@router.get("/finance/{principal}/recaps")
def finance_recaps(
    principal: Principal, backends: BackendsDep, step_up: StepUp = None
) -> FinanceRecaps:
    """The months with a recap."""
    return backends.engine.finance_recaps(principal, step_up)


@router.get("/finance/{principal}/recaps/{month}")
def finance_recap(
    principal: Principal, month: str, backends: BackendsDep, step_up: StepUp = None
) -> FinanceRecap:
    """One month's recap."""
    return backends.engine.finance_recap(principal, month, step_up)


@router.post("/finance/{principal}/imports")
def import_statement(
    principal: Principal,
    body: StatementImportRequest,
    backends: BackendsDep,
    step_up: StepUp = None,
) -> StatementImported:
    """Import a statement export. Needs the passkey every time (decision 255)."""
    return backends.engine.import_statement(principal, body, step_up)


@router.post("/setup/{step_id}/secrets/{field_id}")
def save_secret(
    step_id: str, field_id: str, body: SecretEntry, backends: BackendsDep, step_up: StepUp = None
) -> SetupStep:
    """Save a secret from the secret form. Needs a step-up."""
    return backends.gate.save_setup_secret(step_id, field_id, body.value, step_up)


@router.post("/setup/{step_id}/interview/answer")
def interview_answer(step_id: str, body: InterviewAnswer, backends: BackendsDep) -> SetupStep:
    """Answer Atlas's current question."""
    return backends.engine.interview_answer(step_id, body.text)


@router.post("/setup/{step_id}/interview/confirm")
def interview_confirm(step_id: str, backends: BackendsDep) -> SetupStep:
    """Save what the interview found."""
    return backends.engine.interview_confirm(step_id)


@router.post("/setup/{step_id}/interview/restart")
def interview_restart(step_id: str, backends: BackendsDep) -> SetupStep:
    """Start the interview over."""
    return backends.engine.interview_restart(step_id)
