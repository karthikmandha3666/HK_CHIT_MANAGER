"""Phase 5 API endpoints for payment approvals, rejections, reversals, receipts, and PDF export."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from app.core.rbac import Permission
from app.core.tenancy import TenantContext, require_permission
from app.db.session import get_db
from app.models.enums import ReceiptStatus
from app.schemas.ledger import (
    ApprovalActionResultOut,
    ApprovedPaymentListOut,
    ApprovedPaymentOut,
    PaymentApproveIn,
    PaymentReceiptListOut,
    PaymentRejectIn,
    PaymentReverseIn,
    PaymentSubmissionReviewOut,
    ReceiptVerificationOut,
)
from app.services.ledger_service import (
    approve_payment_submission,
    get_receipt_pdf_bytes,
    get_submission_review_bundle,
    list_approved_payments_for_company,
    list_receipts_for_company,
    reject_payment_submission,
    reverse_approved_payment,
    verify_receipt_by_code,
)

router = APIRouter(tags=["payments-approvals"])


@router.get(
    "/company/payment-submissions/{submission_id}/review",
    response_model=PaymentSubmissionReviewOut,
)
def company_submission_review_detail(
    submission_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_SUBMISSIONS_QUEUE)),
    db: Session = Depends(get_db),
) -> PaymentSubmissionReviewOut:
    """Get submission detail with decision history, approved ledger, and official receipt."""
    return get_submission_review_bundle(db, ctx, submission_id)


@router.post(
    "/company/payment-submissions/{submission_id}/approve",
    response_model=ApprovalActionResultOut,
)
def company_approve_submission(
    submission_id: uuid.UUID,
    payload: PaymentApproveIn,
    request: Request,
    ctx: TenantContext = Depends(require_permission(Permission.APPROVE_PAYMENTS)),
    db: Session = Depends(get_db),
) -> ApprovalActionResultOut:
    """Approve a pending submission atomically (Company Admin only) and issue receipt."""
    ip = request.client.host if request.client else None
    return approve_payment_submission(db, ctx, submission_id, payload, ip_address=ip)


@router.post(
    "/company/payment-submissions/{submission_id}/reject",
    response_model=ApprovalActionResultOut,
)
def company_reject_submission(
    submission_id: uuid.UUID,
    payload: PaymentRejectIn,
    request: Request,
    ctx: TenantContext = Depends(require_permission(Permission.APPROVE_PAYMENTS)),
    db: Session = Depends(get_db),
) -> ApprovalActionResultOut:
    """Reject a pending submission with mandatory reason (zero ledger/receipt created)."""
    ip = request.client.host if request.client else None
    return reject_payment_submission(db, ctx, submission_id, payload, ip_address=ip)


@router.get(
    "/company/approved-payments",
    response_model=ApprovedPaymentListOut,
)
def company_approved_payments_list(
    include_reversed: bool = True,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_RECEIPTS)),
    db: Session = Depends(get_db),
) -> ApprovedPaymentListOut:
    """List verified company approved payments ledger (immutable transactions + reversal status)."""
    return list_approved_payments_for_company(
        db,
        ctx,
        include_reversed=include_reversed,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/company/approved-payments/{approved_payment_id}/reverse",
    response_model=ApprovedPaymentOut,
)
def company_reverse_approved_payment(
    approved_payment_id: uuid.UUID,
    payload: PaymentReverseIn,
    request: Request,
    ctx: TenantContext = Depends(require_permission(Permission.REVERSE_PAYMENTS)),
    db: Session = Depends(get_db),
) -> ApprovedPaymentOut:
    """Reverse an approved payment while preserving original entry and cancelling receipt."""
    ip = request.client.host if request.client else None
    return reverse_approved_payment(db, ctx, approved_payment_id, payload, ip_address=ip)


@router.get(
    "/company/receipts",
    response_model=PaymentReceiptListOut,
)
def company_receipts_list(
    search: str | None = Query(default=None, max_length=120),
    status_filter: ReceiptStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_RECEIPTS)),
    db: Session = Depends(get_db),
) -> PaymentReceiptListOut:
    """List official company payment receipts with sequential numbers."""
    return list_receipts_for_company(
        db,
        ctx,
        search=search,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/company/receipts/verify",
    response_model=ReceiptVerificationOut,
)
def company_verify_receipt(
    code: str = Query(..., min_length=3, max_length=64),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_RECEIPTS)),
    db: Session = Depends(get_db),
) -> ReceiptVerificationOut:
    """Verify authenticity of a company receipt via verification_code or receipt_number."""
    return verify_receipt_by_code(db, ctx, code)


@router.get("/company/receipts/{receipt_id}/pdf")
def company_download_receipt_pdf(
    receipt_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_RECEIPTS)),
    db: Session = Depends(get_db),
) -> Response:
    """Download downloadable PDF version of an official company receipt."""
    pdf_bytes, filename = get_receipt_pdf_bytes(db, ctx, receipt_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
