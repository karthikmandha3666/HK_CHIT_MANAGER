"""Phase 4 API endpoints for payment submissions, due allocations, and private proofs."""

import json
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rbac import Permission
from app.core.tenancy import TenantContext, require_any_permission, require_permission
from app.db.session import get_db
from app.models.enums import PaymentMode, SubmissionStatus, SubmittedByRole
from app.schemas.payment import (
    PaymentAllocationIn,
    PaymentSubmissionCreateIn,
    PaymentSubmissionListOut,
    PaymentSubmissionOut,
    SubmittableDueOut,
)
from app.services.payment_service import (
    attach_proof_file,
    create_payment_submission,
    download_private_proof,
    get_submission_detail_scoped,
    list_agent_member_submittable_dues,
    list_member_submittable_dues,
    list_submissions_for_agent,
    list_submissions_for_company,
    list_submissions_for_member,
    mark_submission_under_verification,
)

router = APIRouter(tags=["payments-submissions"])


async def _parse_submission_form(
    *,
    idempotency_key: str,
    payment_mode: PaymentMode,
    amount_inr: str,
    transaction_date: date,
    allocations_json: str,
    external_transaction_ref: str | None,
    bank_name: str | None,
    notes: str | None,
    member_id: uuid.UUID | None,
    proof_file: UploadFile | None,
) -> tuple[PaymentSubmissionCreateIn, tuple[bytes, str | None, str | None] | None]:
    try:
        parsed_amount = Decimal(amount_inr.strip())
    except InvalidOperation as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid decimal format for amount_inr.",
        ) from exc

    try:
        raw_allocs = json.loads(allocations_json)
        if not isinstance(raw_allocs, list):
            raise ValueError("allocations_json must be a JSON array.")
        alloc_models = [PaymentAllocationIn.model_validate(item) for item in raw_allocs]
        payload = PaymentSubmissionCreateIn(
            idempotency_key=idempotency_key,
            payment_mode=payment_mode,
            amount_inr=parsed_amount,
            transaction_date=transaction_date,
            external_transaction_ref=external_transaction_ref,
            bank_name=bank_name,
            notes=notes,
            member_id=member_id,
            allocations=alloc_models,
        )
    except (json.JSONDecodeError, ValueError, ValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    proof_tuple: tuple[bytes, str | None, str | None] | None = None
    if proof_file is not None and (proof_file.filename or proof_file.content_type):
        raw_bytes = await proof_file.read()
        proof_tuple = (raw_bytes, proof_file.content_type, proof_file.filename)
    return payload, proof_tuple


# ---------------------------------------------------------------------------
# Member Portal — Payment Submissions
# ---------------------------------------------------------------------------


@router.get("/member/payment-dues", response_model=list[SubmittableDueOut])
def get_member_payment_dues(
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_SUBMISSIONS)),
    db: Session = Depends(get_db),
) -> list[SubmittableDueOut]:
    """List the member's own instalment dues with remaining submittable INR."""
    return list_member_submittable_dues(db, ctx=ctx)


@router.post(
    "/member/payment-submissions",
    response_model=PaymentSubmissionOut,
    status_code=status.HTTP_201_CREATED,
)
async def submit_member_payment(
    response: Response,
    idempotency_key: str = Form(...),
    payment_mode: PaymentMode = Form(...),
    amount_inr: str = Form(...),
    transaction_date: date = Form(...),
    allocations_json: str = Form(...),
    external_transaction_ref: str | None = Form(default=None),
    bank_name: str | None = Form(default=None),
    notes: str | None = Form(default=None),
    proof_file: UploadFile | None = File(default=None),
    ctx: TenantContext = Depends(require_permission(Permission.SUBMIT_PAYMENT_EVIDENCE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PaymentSubmissionOut:
    """Submit UPI or bank transfer payment information + evidence for admin verification."""
    payload, proof_tuple = await _parse_submission_form(
        idempotency_key=idempotency_key,
        payment_mode=payment_mode,
        amount_inr=amount_inr,
        transaction_date=transaction_date,
        allocations_json=allocations_json,
        external_transaction_ref=external_transaction_ref,
        bank_name=bank_name,
        notes=notes,
        member_id=None,
        proof_file=proof_file,
    )
    out, created_new = create_payment_submission(
        db,
        settings=settings,
        ctx=ctx,
        payload=payload,
        actor_role=SubmittedByRole.MEMBER,
        proof_upload=proof_tuple,
    )
    if not created_new:
        response.status_code = status.HTTP_200_OK
    return out


@router.get("/member/payment-submissions", response_model=PaymentSubmissionListOut)
def get_member_submission_history(
    status_filter: SubmissionStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_SUBMISSIONS)),
    db: Session = Depends(get_db),
) -> PaymentSubmissionListOut:
    """List the member's own payment submission history."""
    return list_submissions_for_member(
        db, ctx=ctx, status_filter=status_filter, page=page, page_size=page_size
    )


@router.get("/member/payment-submissions/{submission_id}", response_model=PaymentSubmissionOut)
def get_member_submission_detail(
    submission_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_SUBMISSIONS)),
    db: Session = Depends(get_db),
) -> PaymentSubmissionOut:
    """Inspect a member's own payment submission details."""
    return get_submission_detail_scoped(db, ctx=ctx, submission_id=submission_id)


@router.post(
    "/member/payment-submissions/{submission_id}/proof",
    response_model=PaymentSubmissionOut,
)
async def upload_member_additional_proof(
    submission_id: uuid.UUID,
    proof_file: UploadFile = File(...),
    ctx: TenantContext = Depends(require_permission(Permission.SUBMIT_PAYMENT_EVIDENCE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PaymentSubmissionOut:
    """Attach an additional private proof file to the member's own open submission."""
    raw = await proof_file.read()
    return attach_proof_file(
        db,
        settings=settings,
        ctx=ctx,
        submission_id=submission_id,
        proof_upload=(raw, proof_file.content_type, proof_file.filename),
    )


# ---------------------------------------------------------------------------
# Collection Agent Portal — Cash & Assigned Member Collections
# ---------------------------------------------------------------------------


@router.get("/agent/members/{member_id}/payment-dues", response_model=list[SubmittableDueOut])
def get_agent_assigned_member_dues(
    member_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_ASSIGNED_SUBMISSIONS)),
    db: Session = Depends(get_db),
) -> list[SubmittableDueOut]:
    """List payable/submittable dues for an assigned member."""
    return list_agent_member_submittable_dues(db, ctx=ctx, member_id=member_id)


@router.post(
    "/agent/payment-submissions",
    response_model=PaymentSubmissionOut,
    status_code=status.HTTP_201_CREATED,
)
async def submit_agent_collection(
    response: Response,
    member_id: uuid.UUID = Form(...),
    idempotency_key: str = Form(...),
    payment_mode: PaymentMode = Form(default=PaymentMode.CASH),
    amount_inr: str = Form(...),
    transaction_date: date = Form(...),
    allocations_json: str = Form(...),
    external_transaction_ref: str | None = Form(default=None),
    bank_name: str | None = Form(default=None),
    notes: str | None = Form(default=None),
    proof_file: UploadFile | None = File(default=None),
    ctx: TenantContext = Depends(require_permission(Permission.RECORD_CASH_COLLECTION)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PaymentSubmissionOut:
    """Record cash collection (provisional acknowledgement) or assigned member proof."""
    payload, proof_tuple = await _parse_submission_form(
        idempotency_key=idempotency_key,
        payment_mode=payment_mode,
        amount_inr=amount_inr,
        transaction_date=transaction_date,
        allocations_json=allocations_json,
        external_transaction_ref=external_transaction_ref,
        bank_name=bank_name,
        notes=notes,
        member_id=member_id,
        proof_file=proof_file,
    )
    out, created_new = create_payment_submission(
        db,
        settings=settings,
        ctx=ctx,
        payload=payload,
        actor_role=SubmittedByRole.COLLECTION_AGENT,
        proof_upload=proof_tuple,
    )
    if not created_new:
        response.status_code = status.HTTP_200_OK
    return out


@router.get("/agent/payment-submissions", response_model=PaymentSubmissionListOut)
def get_agent_submission_history(
    member_id: uuid.UUID | None = Query(default=None),
    status_filter: SubmissionStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_ASSIGNED_SUBMISSIONS)),
    db: Session = Depends(get_db),
) -> PaymentSubmissionListOut:
    """List collections and submissions strictly for members assigned to the agent."""
    return list_submissions_for_agent(
        db,
        ctx=ctx,
        member_id=member_id,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get("/agent/payment-submissions/{submission_id}", response_model=PaymentSubmissionOut)
def get_agent_submission_detail(
    submission_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_ASSIGNED_SUBMISSIONS)),
    db: Session = Depends(get_db),
) -> PaymentSubmissionOut:
    """Inspect a submission belonging to an assigned member."""
    return get_submission_detail_scoped(db, ctx=ctx, submission_id=submission_id)


# ---------------------------------------------------------------------------
# Company Admin Verification Intake View (Phase 4 Triage Only)
# ---------------------------------------------------------------------------


@router.get("/company/payment-submissions", response_model=PaymentSubmissionListOut)
def get_company_payment_submissions(
    status_filter: SubmissionStatus | None = Query(default=None, alias="status"),
    payment_mode: PaymentMode | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_SUBMISSIONS_QUEUE)),
    db: Session = Depends(get_db),
) -> PaymentSubmissionListOut:
    """List submitted payment entries for the company (approval & receipts are Phase 5)."""
    return list_submissions_for_company(
        db,
        ctx=ctx,
        status_filter=status_filter,
        payment_mode=payment_mode,
        page=page,
        page_size=page_size,
    )


@router.get("/company/payment-submissions/{submission_id}", response_model=PaymentSubmissionOut)
def get_company_payment_submission_detail(
    submission_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_SUBMISSIONS_QUEUE)),
    db: Session = Depends(get_db),
) -> PaymentSubmissionOut:
    """View submission details and proof evidence in the active company."""
    return get_submission_detail_scoped(db, ctx=ctx, submission_id=submission_id)


@router.post(
    "/company/payment-submissions/{submission_id}/start-verification",
    response_model=PaymentSubmissionOut,
)
def begin_submission_verification(
    submission_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.APPROVE_PAYMENTS)),
    db: Session = Depends(get_db),
) -> PaymentSubmissionOut:
    """Transition a SUBMITTED payment to UNDER_VERIFICATION (no approval/receipt in Phase 4)."""
    return mark_submission_under_verification(db, ctx=ctx, submission_id=submission_id)


# ---------------------------------------------------------------------------
# Private Proof File Download (Strictly Authenticated + Tenant/Role Checked)
# ---------------------------------------------------------------------------


@router.get("/payments/proofs/{proof_id}/download")
def download_payment_proof_file(
    proof_id: uuid.UUID,
    ctx: TenantContext = Depends(
        require_any_permission(
            Permission.VIEW_OWN_SUBMISSIONS,
            Permission.VIEW_ASSIGNED_SUBMISSIONS,
            Permission.VIEW_SUBMISSIONS_QUEUE,
        )
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Stream private proof file strictly to authorized member, assigned agent, or admin."""
    raw_bytes, content_type, filename = download_private_proof(
        db, settings=settings, ctx=ctx, proof_id=proof_id
    )
    safe_disposition_name = filename.replace('"', "")
    return Response(
        content=raw_bytes,
        media_type=content_type,
        headers={
            "Content-Disposition": f'inline; filename="{safe_disposition_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
