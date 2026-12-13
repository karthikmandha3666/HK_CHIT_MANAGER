"""Service layer for Phase 5 payment approvals, receipts, verification, reversals, and alerts."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core.tenancy import TenantContext
from app.models.directory import AgentProfile, MemberProfile
from app.models.enums import (
    DueStatus,
    OrganisationRole,
    PaymentDecisionType,
    ReceiptStatus,
    SubmissionStatus,
)
from app.models.ledger import (
    ApprovedPayment,
    ApprovedPaymentAllocation,
    MemberNotification,
    OrganisationReceiptCounter,
    PaymentDecision,
    PaymentReceipt,
    PaymentReversal,
)
from app.models.organisation import CompanyProfile, Organisation
from app.models.payment import PaymentSubmission, PaymentSubmissionAllocation
from app.models.scheme import ChitScheme, SchemeSubscription, SubscriptionDue
from app.schemas.ledger import (
    ApprovalActionResultOut,
    ApprovedAllocationOut,
    ApprovedPaymentListOut,
    ApprovedPaymentOut,
    PaymentApproveIn,
    PaymentDecisionOut,
    PaymentReceiptListOut,
    PaymentReceiptOut,
    PaymentRejectIn,
    PaymentReversalOut,
    PaymentReverseIn,
    PaymentSubmissionReviewOut,
    ReceiptVerificationOut,
)
from app.services.audit_service import record_audit_event
from app.services.payment_service import _serialize_submission
from app.services.pdf_service import ReceiptAllocationLine, ReceiptPdfData, build_receipt_pdf_bytes


def _generate_ref(prefix: str) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    return f"{prefix}-{stamp}-{uuid.uuid4().hex[:6].upper()}"


def _serialize_decision(dec: PaymentDecision) -> PaymentDecisionOut:
    return PaymentDecisionOut(
        id=dec.id,
        payment_submission_id=dec.payment_submission_id,
        decided_by_user_id=dec.decided_by_user_id,
        decision=dec.decision,
        reason=dec.reason,
        decided_at=dec.decided_at,
    )


def _fetch_approved_allocations(
    db: Session, approved_payment_id: uuid.UUID
) -> list[ApprovedAllocationOut]:
    rows = db.execute(
        select(ApprovedPaymentAllocation, SubscriptionDue, SchemeSubscription, ChitScheme)
        .join(SubscriptionDue, SubscriptionDue.id == ApprovedPaymentAllocation.subscription_due_id)
        .join(SchemeSubscription, SchemeSubscription.id == SubscriptionDue.subscription_id)
        .join(ChitScheme, ChitScheme.id == SubscriptionDue.scheme_id)
        .where(ApprovedPaymentAllocation.approved_payment_id == approved_payment_id)
        .order_by(SubscriptionDue.instalment_number.asc(), SubscriptionDue.due_date.asc())
    ).all()
    return [
        ApprovedAllocationOut(
            id=alloc.id,
            subscription_due_id=due.id,
            scheme_id=scheme.id,
            scheme_code=scheme.scheme_code,
            scheme_name=scheme.name,
            ticket_number=ticket.ticket_number,
            instalment_number=due.instalment_number,
            due_date=due.due_date,
            allocated_amount_inr=alloc.allocated_amount_inr,
            is_reversed=alloc.is_reversed,
        )
        for alloc, due, ticket, scheme in rows
    ]


def _serialize_receipt(
    db: Session,
    receipt: PaymentReceipt,
    *,
    approved_payment: ApprovedPayment | None = None,
    allocations: list[ApprovedAllocationOut] | None = None,
    pdf_prefix: str = "/api/v1/company/receipts",
) -> PaymentReceiptOut:
    ap = approved_payment or db.scalar(
        select(ApprovedPayment).where(ApprovedPayment.id == receipt.approved_payment_id)
    )
    member = db.scalar(select(MemberProfile).where(MemberProfile.id == receipt.member_id))
    alloc_out = (
        allocations
        if allocations is not None
        else _fetch_approved_allocations(db, receipt.approved_payment_id)
    )
    return PaymentReceiptOut(
        id=receipt.id,
        organisation_id=receipt.organisation_id,
        approved_payment_id=receipt.approved_payment_id,
        member_id=receipt.member_id,
        member_code=member.member_code if member else "",
        member_name=member.full_name if member else "",
        receipt_number=receipt.receipt_number,
        verification_code=receipt.verification_code,
        amount_inr=receipt.amount_inr,
        payment_mode=ap.payment_mode if ap else receipt.approved_payment.payment_mode,
        transaction_date=ap.transaction_date if ap else receipt.approved_payment.transaction_date,
        issued_at=receipt.issued_at,
        status=receipt.status,
        cancellation_reason=receipt.cancellation_reason,
        pdf_download_path=f"{pdf_prefix}/{receipt.id}/pdf",
        allocations=alloc_out,
    )


def _serialize_approved_payment(
    db: Session, ap: ApprovedPayment, *, pdf_prefix: str = "/api/v1/company/receipts"
) -> ApprovedPaymentOut:
    sub = db.scalar(
        select(PaymentSubmission).where(PaymentSubmission.id == ap.payment_submission_id)
    )
    member = db.scalar(select(MemberProfile).where(MemberProfile.id == ap.member_id))
    agent = (
        db.scalar(select(AgentProfile).where(AgentProfile.id == ap.collected_by_agent_id))
        if ap.collected_by_agent_id
        else None
    )
    allocs = _fetch_approved_allocations(db, ap.id)
    receipt = db.scalar(select(PaymentReceipt).where(PaymentReceipt.approved_payment_id == ap.id))
    reversal = db.scalar(
        select(PaymentReversal).where(PaymentReversal.approved_payment_id == ap.id)
    )

    receipt_out = (
        _serialize_receipt(
            db, receipt, approved_payment=ap, allocations=allocs, pdf_prefix=pdf_prefix
        )
        if receipt
        else None
    )
    reversal_out = (
        PaymentReversalOut(
            id=reversal.id,
            approved_payment_id=reversal.approved_payment_id,
            reversal_reference=reversal.reversal_reference,
            reversal_amount_inr=reversal.reversal_amount_inr,
            reason=reversal.reason,
            adjustment_notes=reversal.adjustment_notes,
            reversed_by_user_id=reversal.reversed_by_user_id,
            reversed_at=reversal.reversed_at,
        )
        if reversal
        else None
    )
    return ApprovedPaymentOut(
        id=ap.id,
        organisation_id=ap.organisation_id,
        payment_submission_id=ap.payment_submission_id,
        submission_reference=sub.submission_reference if sub else "",
        member_id=ap.member_id,
        member_code=member.member_code if member else "",
        member_name=member.full_name if member else "",
        collected_by_agent_id=ap.collected_by_agent_id,
        collected_by_agent_name=agent.full_name if agent else None,
        approved_by_user_id=ap.approved_by_user_id,
        approved_at=ap.approved_at,
        payment_mode=ap.payment_mode,
        amount_inr=ap.amount_inr,
        transaction_date=ap.transaction_date,
        external_transaction_ref=ap.external_transaction_ref,
        provisional_ack_number=ap.provisional_ack_number,
        approval_remarks=ap.approval_remarks,
        is_reversed=ap.is_reversed,
        reversed_at=ap.reversed_at,
        receipt=receipt_out,
        reversal=reversal_out,
        allocations=allocs,
    )


def _next_receipt_sequence(db: Session, organisation_id: uuid.UUID) -> int:
    """Atomically increment and return per-organisation sequential receipt number counter."""
    counter = db.scalar(
        select(OrganisationReceiptCounter)
        .where(OrganisationReceiptCounter.organisation_id == organisation_id)
        .with_for_update()
    )
    if counter is None:
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
            {"lock_key": f"rcpt_seq:{organisation_id}"},
        )
        counter = db.scalar(
            select(OrganisationReceiptCounter)
            .where(OrganisationReceiptCounter.organisation_id == organisation_id)
            .with_for_update()
        )
        if counter is None:
            counter = OrganisationReceiptCounter(organisation_id=organisation_id, last_sequence=0)
            db.add(counter)
            db.flush()

    counter.last_sequence += 1
    db.flush()
    return counter.last_sequence


def _recompute_due_status(db: Session, organisation_id: uuid.UUID, due: SubscriptionDue) -> None:
    """Set SubscriptionDue.status strictly from non-reversed ApprovedPaymentAllocation totals."""
    if due.status in (DueStatus.WAIVED, DueStatus.CANCELLED):
        return
    settled_sum = db.scalar(
        select(func.coalesce(func.sum(ApprovedPaymentAllocation.allocated_amount_inr), 0)).where(
            ApprovedPaymentAllocation.organisation_id == organisation_id,
            ApprovedPaymentAllocation.subscription_due_id == due.id,
            ApprovedPaymentAllocation.is_reversed.is_(False),
        )
    )
    settled = Decimal(settled_sum or 0).quantize(Decimal("0.01"))
    due_amount = Decimal(due.amount_due_inr).quantize(Decimal("0.01"))

    if settled >= due_amount and due_amount > Decimal("0.00"):
        due.status = DueStatus.APPROVED
    elif settled > Decimal("0.00"):
        due.status = DueStatus.PARTIALLY_PAID
    elif due.due_date <= date.today():
        due.status = DueStatus.DUE
    else:
        due.status = DueStatus.PENDING


def get_submission_review_bundle(
    db: Session, ctx: TenantContext, submission_id: uuid.UUID
) -> PaymentSubmissionReviewOut:
    """Return full submission detail, decision history, ledger, and receipt for admin review."""
    sub = db.scalar(
        select(PaymentSubmission).where(
            PaymentSubmission.organisation_id == ctx.organisation.id,
            PaymentSubmission.id == submission_id,
        )
    )
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment submission not found."
        )
    decisions = list(
        db.scalars(
            select(PaymentDecision)
            .where(
                PaymentDecision.organisation_id == ctx.organisation.id,
                PaymentDecision.payment_submission_id == sub.id,
            )
            .order_by(PaymentDecision.decided_at.asc())
        )
    )
    ap = db.scalar(
        select(ApprovedPayment).where(
            ApprovedPayment.organisation_id == ctx.organisation.id,
            ApprovedPayment.payment_submission_id == sub.id,
        )
    )
    return PaymentSubmissionReviewOut(
        submission=_serialize_submission(db, sub),
        decisions=[_serialize_decision(d) for d in decisions],
        approved_payment=_serialize_approved_payment(db, ap) if ap else None,
    )


def approve_payment_submission(
    db: Session,
    ctx: TenantContext,
    submission_id: uuid.UUID,
    payload: PaymentApproveIn,
    *,
    ip_address: str | None = None,
) -> ApprovalActionResultOut:
    """Atomically verify a payment submission, allocate dues, record ledger, and issue a receipt."""
    sub = db.scalar(
        select(PaymentSubmission)
        .where(
            PaymentSubmission.organisation_id == ctx.organisation.id,
            PaymentSubmission.id == submission_id,
        )
        .with_for_update()
    )
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment submission not found."
        )
    if sub.status == SubmissionStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Payment submission has already been approved.",
        )
    if sub.status not in (SubmissionStatus.SUBMITTED, SubmissionStatus.UNDER_VERIFICATION):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot approve payment submission in {sub.status.value} status.",
        )

    existing_ap = db.scalar(
        select(ApprovedPayment).where(ApprovedPayment.payment_submission_id == sub.id)
    )
    if existing_ap is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An approved ledger record already exists for this submission.",
        )

    sub_allocs = list(
        db.scalars(
            select(PaymentSubmissionAllocation)
            .where(
                PaymentSubmissionAllocation.organisation_id == ctx.organisation.id,
                PaymentSubmissionAllocation.payment_submission_id == sub.id,
            )
            .order_by(PaymentSubmissionAllocation.subscription_due_id.asc())
        )
    )
    if not sub_allocs:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Submission contains no due allocations.",
        )

    alloc_sum = sum(
        (Decimal(a.allocated_amount_inr).quantize(Decimal("0.01")) for a in sub_allocs),
        Decimal("0.00"),
    )
    if alloc_sum != Decimal(sub.amount_inr).quantize(Decimal("0.01")):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Submission allocations do not match payment amount.",
        )

    due_ids = [a.subscription_due_id for a in sub_allocs]
    locked_dues = {
        due.id: due
        for due in db.scalars(
            select(SubscriptionDue)
            .where(
                SubscriptionDue.organisation_id == ctx.organisation.id,
                SubscriptionDue.id.in_(due_ids),
            )
            .order_by(SubscriptionDue.id.asc())
            .with_for_update()
        )
    }

    for alloc in sub_allocs:
        due = locked_dues.get(alloc.subscription_due_id)
        if due is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Allocated subscription due no longer exists.",
            )
        if due.status in (DueStatus.WAIVED, DueStatus.CANCELLED):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Instalment #{due.instalment_number} is {due.status.value} "
                    "and cannot be settled."
                ),
            )
        prior_approved = db.scalar(
            select(
                func.coalesce(func.sum(ApprovedPaymentAllocation.allocated_amount_inr), 0)
            ).where(
                ApprovedPaymentAllocation.organisation_id == ctx.organisation.id,
                ApprovedPaymentAllocation.subscription_due_id == due.id,
                ApprovedPaymentAllocation.is_reversed.is_(False),
            )
        )
        prior_amt = Decimal(prior_approved or 0).quantize(Decimal("0.01"))
        alloc_amt = Decimal(alloc.allocated_amount_inr).quantize(Decimal("0.01"))
        due_amt = Decimal(due.amount_due_inr).quantize(Decimal("0.01"))
        if prior_amt + alloc_amt > due_amt:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Allocation INR {alloc_amt} for instalment #{due.instalment_number} exceeds "
                    f"remaining due balance (already settled INR {prior_amt} of {due_amt})."
                ),
            )

    now = datetime.now(UTC)
    ap = ApprovedPayment(
        organisation_id=ctx.organisation.id,
        payment_submission_id=sub.id,
        member_id=sub.member_id,
        collected_by_agent_id=sub.collected_by_agent_id,
        approved_by_user_id=ctx.user.id,
        approved_at=now,
        payment_mode=sub.payment_mode,
        amount_inr=sub.amount_inr,
        transaction_date=sub.transaction_date,
        external_transaction_ref=sub.external_transaction_ref,
        provisional_ack_number=sub.provisional_ack_number,
        approval_remarks=(payload.approval_remarks or "").strip() or None,
        is_reversed=False,
    )
    db.add(ap)
    db.flush()

    for alloc in sub_allocs:
        due = locked_dues[alloc.subscription_due_id]
        db.add(
            ApprovedPaymentAllocation(
                organisation_id=ctx.organisation.id,
                approved_payment_id=ap.id,
                subscription_due_id=due.id,
                scheme_id=alloc.scheme_id,
                allocated_amount_inr=alloc.allocated_amount_inr,
                is_reversed=False,
            )
        )
    db.flush()

    for due in locked_dues.values():
        _recompute_due_status(db, ctx.organisation.id, due)

    seq = _next_receipt_sequence(db, ctx.organisation.id)
    receipt_number = f"RCPT-{now.year}-{seq:05d}"
    verification_code = f"HK-{now.year}-{seq:05d}-{uuid.uuid4().hex[:8].upper()}"

    receipt = PaymentReceipt(
        organisation_id=ctx.organisation.id,
        approved_payment_id=ap.id,
        member_id=sub.member_id,
        receipt_number=receipt_number,
        verification_code=verification_code,
        amount_inr=ap.amount_inr,
        issued_at=now,
        issued_by_user_id=ctx.user.id,
        status=ReceiptStatus.ISSUED,
    )
    db.add(receipt)
    db.flush()

    sub.status = SubmissionStatus.APPROVED
    decision = PaymentDecision(
        organisation_id=ctx.organisation.id,
        payment_submission_id=sub.id,
        decided_by_user_id=ctx.user.id,
        decision=PaymentDecisionType.APPROVE,
        reason=ap.approval_remarks,
        decided_at=now,
    )
    db.add(decision)

    member = db.scalar(select(MemberProfile).where(MemberProfile.id == sub.member_id))
    db.add(
        MemberNotification(
            organisation_id=ctx.organisation.id,
            member_id=sub.member_id,
            user_id=member.user_id if member else None,
            category="PAYMENT_APPROVED",
            title=f"Payment Approved - Receipt {receipt_number}",
            body=(
                f"Your {sub.payment_mode.value} payment of INR {sub.amount_inr:,.2f} "
                f"({sub.submission_reference}) is verified. Receipt {receipt_number} is ready."
            ),
            related_resource_type="payment_receipt",
            related_resource_id=str(receipt.id),
            is_read=False,
        )
    )

    record_audit_event(
        db,
        event_type="PAYMENT_APPROVED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="approved_payment",
        resource_id=str(ap.id),
        details={
            "payment_submission_id": str(sub.id),
            "submission_reference": sub.submission_reference,
            "receipt_number": receipt_number,
            "amount_inr": str(ap.amount_inr),
            "payment_mode": ap.payment_mode.value,
        },
        ip_address=ip_address,
    )
    record_audit_event(
        db,
        event_type="RECEIPT_ISSUED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="payment_receipt",
        resource_id=str(receipt.id),
        details={
            "receipt_number": receipt_number,
            "verification_code": verification_code,
            "approved_payment_id": str(ap.id),
        },
        ip_address=ip_address,
    )
    db.flush()

    result = ApprovalActionResultOut(
        submission_status=sub.status,
        decision=_serialize_decision(decision),
        approved_payment=_serialize_approved_payment(db, ap),
    )
    db.commit()
    return result


def reject_payment_submission(
    db: Session,
    ctx: TenantContext,
    submission_id: uuid.UUID,
    payload: PaymentRejectIn,
    *,
    ip_address: str | None = None,
) -> ApprovalActionResultOut:
    """Reject submission with mandatory reason. Never creates an approved payment or receipt."""
    sub = db.scalar(
        select(PaymentSubmission)
        .where(
            PaymentSubmission.organisation_id == ctx.organisation.id,
            PaymentSubmission.id == submission_id,
        )
        .with_for_update()
    )
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment submission not found."
        )
    if sub.status not in (SubmissionStatus.SUBMITTED, SubmissionStatus.UNDER_VERIFICATION):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot reject payment submission in {sub.status.value} status.",
        )

    now = datetime.now(UTC)
    sub.status = SubmissionStatus.REJECTED
    sub.rejection_reason = payload.rejection_reason

    decision = PaymentDecision(
        organisation_id=ctx.organisation.id,
        payment_submission_id=sub.id,
        decided_by_user_id=ctx.user.id,
        decision=PaymentDecisionType.REJECT,
        reason=payload.rejection_reason,
        decided_at=now,
    )
    db.add(decision)

    member = db.scalar(select(MemberProfile).where(MemberProfile.id == sub.member_id))
    db.add(
        MemberNotification(
            organisation_id=ctx.organisation.id,
            member_id=sub.member_id,
            user_id=member.user_id if member else None,
            category="PAYMENT_REJECTED",
            title=f"Payment Rejected - {sub.submission_reference}",
            body=(
                f"Your payment submission {sub.submission_reference} (INR {sub.amount_inr:,.2f}) "
                f"was rejected: {payload.rejection_reason}"
            ),
            related_resource_type="payment_submission",
            related_resource_id=str(sub.id),
            is_read=False,
        )
    )

    record_audit_event(
        db,
        event_type="PAYMENT_REJECTED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="payment_submission",
        resource_id=str(sub.id),
        details={
            "submission_reference": sub.submission_reference,
            "rejection_reason": payload.rejection_reason,
            "amount_inr": str(sub.amount_inr),
        },
        ip_address=ip_address,
    )
    db.flush()

    result = ApprovalActionResultOut(
        submission_status=sub.status,
        decision=_serialize_decision(decision),
        approved_payment=None,
    )
    db.commit()
    return result


def reverse_approved_payment(
    db: Session,
    ctx: TenantContext,
    approved_payment_id: uuid.UUID,
    payload: PaymentReverseIn,
    *,
    ip_address: str | None = None,
) -> ApprovedPaymentOut:
    """Reverse an approved payment while preserving the original immutable transaction."""
    ap = db.scalar(
        select(ApprovedPayment)
        .where(
            ApprovedPayment.organisation_id == ctx.organisation.id,
            ApprovedPayment.id == approved_payment_id,
        )
        .with_for_update()
    )
    if ap is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Approved payment not found."
        )
    if ap.is_reversed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Approved payment has already been reversed.",
        )

    sub = db.scalar(
        select(PaymentSubmission)
        .where(
            PaymentSubmission.organisation_id == ctx.organisation.id,
            PaymentSubmission.id == ap.payment_submission_id,
        )
        .with_for_update()
    )
    receipt = db.scalar(
        select(PaymentReceipt)
        .where(
            PaymentReceipt.organisation_id == ctx.organisation.id,
            PaymentReceipt.approved_payment_id == ap.id,
        )
        .with_for_update()
    )
    allocs = list(
        db.scalars(
            select(ApprovedPaymentAllocation)
            .where(
                ApprovedPaymentAllocation.organisation_id == ctx.organisation.id,
                ApprovedPaymentAllocation.approved_payment_id == ap.id,
            )
            .order_by(ApprovedPaymentAllocation.subscription_due_id.asc())
            .with_for_update()
        )
    )
    due_ids = [a.subscription_due_id for a in allocs]
    locked_dues = list(
        db.scalars(
            select(SubscriptionDue)
            .where(
                SubscriptionDue.organisation_id == ctx.organisation.id,
                SubscriptionDue.id.in_(due_ids),
            )
            .order_by(SubscriptionDue.id.asc())
            .with_for_update()
        )
    )

    now = datetime.now(UTC)
    ap.is_reversed = True
    ap.reversed_at = now
    ap.reversed_by_user_id = ctx.user.id

    for alloc in allocs:
        alloc.is_reversed = True

    reversal_ref = _generate_ref("REV")
    reversal = PaymentReversal(
        organisation_id=ctx.organisation.id,
        approved_payment_id=ap.id,
        reversed_by_user_id=ctx.user.id,
        reversal_reference=reversal_ref,
        reversal_amount_inr=ap.amount_inr,
        reason=payload.reason,
        adjustment_notes=(payload.adjustment_notes or "").strip() or None,
        reversed_at=now,
    )
    db.add(reversal)

    if sub is not None:
        sub.status = SubmissionStatus.REVERSED
    if receipt is not None:
        receipt.status = ReceiptStatus.CANCELLED_ON_REVERSAL
        receipt.cancellation_reason = payload.reason

    db.flush()
    for due in locked_dues:
        _recompute_due_status(db, ctx.organisation.id, due)

    db.add(
        PaymentDecision(
            organisation_id=ctx.organisation.id,
            payment_submission_id=ap.payment_submission_id,
            decided_by_user_id=ctx.user.id,
            decision=PaymentDecisionType.REVERSE,
            reason=payload.reason,
            decided_at=now,
        )
    )

    member = db.scalar(select(MemberProfile).where(MemberProfile.id == ap.member_id))
    rcpt_label = receipt.receipt_number if receipt else sub.submission_reference if sub else ""
    db.add(
        MemberNotification(
            organisation_id=ctx.organisation.id,
            member_id=ap.member_id,
            user_id=member.user_id if member else None,
            category="PAYMENT_REVERSED",
            title=f"Payment Reversed - {receipt.receipt_number if receipt else reversal_ref}",
            body=(
                f"Approved payment of INR {ap.amount_inr:,.2f}"
                f"{f' (Receipt {receipt.receipt_number})' if receipt else ''} "
                f"was reversed ({reversal_ref}): {payload.reason}"
            ),
            related_resource_type="approved_payment",
            related_resource_id=str(ap.id),
            is_read=False,
        )
    )

    record_audit_event(
        db,
        event_type="PAYMENT_REVERSED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="approved_payment",
        resource_id=str(ap.id),
        details={
            "reversal_reference": reversal_ref,
            "reversal_amount_inr": str(ap.amount_inr),
            "reason": payload.reason,
            "receipt_number": rcpt_label,
        },
        ip_address=ip_address,
    )
    db.flush()

    out = _serialize_approved_payment(db, ap)
    db.commit()
    return out


def list_approved_payments_for_company(
    db: Session,
    ctx: TenantContext,
    *,
    include_reversed: bool = True,
    page: int = 1,
    page_size: int = 20,
) -> ApprovedPaymentListOut:
    """List Company Admin approved payment ledger entries with non-reversed total."""
    stmt = select(ApprovedPayment).where(ApprovedPayment.organisation_id == ctx.organisation.id)
    if not include_reversed:
        stmt = stmt.where(ApprovedPayment.is_reversed.is_(False))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    active_sum = db.scalar(
        select(func.coalesce(func.sum(ApprovedPayment.amount_inr), 0)).where(
            ApprovedPayment.organisation_id == ctx.organisation.id,
            ApprovedPayment.is_reversed.is_(False),
        )
    )
    rows = list(
        db.scalars(
            stmt.order_by(ApprovedPayment.approved_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return ApprovedPaymentListOut(
        items=[_serialize_approved_payment(db, ap) for ap in rows],
        total=total,
        total_active_inr=Decimal(active_sum or 0).quantize(Decimal("0.01")),
        page=page,
        page_size=page_size,
    )


def list_receipts_for_company(
    db: Session,
    ctx: TenantContext,
    *,
    search: str | None = None,
    status_filter: ReceiptStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaymentReceiptListOut:
    """List official company receipts with optional search by receipt/member/verification code."""
    stmt = (
        select(PaymentReceipt)
        .join(MemberProfile, MemberProfile.id == PaymentReceipt.member_id)
        .where(PaymentReceipt.organisation_id == ctx.organisation.id)
    )
    if status_filter is not None:
        stmt = stmt.where(PaymentReceipt.status == status_filter)
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                PaymentReceipt.receipt_number.ilike(q),
                PaymentReceipt.verification_code.ilike(q),
                MemberProfile.full_name.ilike(q),
                MemberProfile.member_code.ilike(q),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    issued_sum = db.scalar(
        select(func.coalesce(func.sum(PaymentReceipt.amount_inr), 0)).where(
            PaymentReceipt.organisation_id == ctx.organisation.id,
            PaymentReceipt.status == ReceiptStatus.ISSUED,
        )
    )
    rows = list(
        db.scalars(
            stmt.order_by(PaymentReceipt.issued_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return PaymentReceiptListOut(
        items=[_serialize_receipt(db, r) for r in rows],
        total=total,
        total_issued_inr=Decimal(issued_sum or 0).quantize(Decimal("0.01")),
        page=page,
        page_size=page_size,
    )


def verify_receipt_by_code(
    db: Session,
    ctx: TenantContext,
    code: str,
) -> ReceiptVerificationOut:
    """Verify authenticity of a tenant receipt by verification_code or receipt_number."""
    cleaned = code.strip()
    receipt = db.scalar(
        select(PaymentReceipt).where(
            PaymentReceipt.organisation_id == ctx.organisation.id,
            or_(
                PaymentReceipt.verification_code == cleaned,
                PaymentReceipt.receipt_number == cleaned,
            ),
        )
    )
    if receipt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No receipt matches that verification code or receipt number in this company.",
        )

    if ctx.membership.role == OrganisationRole.MEMBER:
        member_self = db.scalar(
            select(MemberProfile).where(
                MemberProfile.organisation_id == ctx.organisation.id,
                MemberProfile.user_id == ctx.user.id,
            )
        )
        if member_self is None or receipt.member_id != member_self.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Members may verify only their own receipts.",
            )

    ap = db.scalar(select(ApprovedPayment).where(ApprovedPayment.id == receipt.approved_payment_id))
    member = db.scalar(select(MemberProfile).where(MemberProfile.id == receipt.member_id))
    allocs = _fetch_approved_allocations(db, receipt.approved_payment_id)
    return ReceiptVerificationOut(
        valid=receipt.status == ReceiptStatus.ISSUED,
        receipt_number=receipt.receipt_number,
        verification_code=receipt.verification_code,
        organisation_name=ctx.organisation.name,
        member_code=member.member_code if member else "",
        member_name=member.full_name if member else "",
        amount_inr=receipt.amount_inr,
        payment_mode=ap.payment_mode,
        transaction_date=ap.transaction_date,
        issued_at=receipt.issued_at,
        status=receipt.status,
        cancellation_reason=receipt.cancellation_reason,
        allocations=allocs,
    )


def get_receipt_pdf_bytes(
    db: Session,
    ctx: TenantContext,
    receipt_id: uuid.UUID,
    *,
    enforce_member_ownership: bool = False,
) -> tuple[bytes, str]:
    """Build PDF bytes for a tenant receipt with strict role/member scoping."""
    receipt = db.scalar(
        select(PaymentReceipt).where(
            PaymentReceipt.organisation_id == ctx.organisation.id,
            PaymentReceipt.id == receipt_id,
        )
    )
    if receipt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")

    if enforce_member_ownership or ctx.membership.role == OrganisationRole.MEMBER:
        member_self = db.scalar(
            select(MemberProfile).where(
                MemberProfile.organisation_id == ctx.organisation.id,
                MemberProfile.user_id == ctx.user.id,
            )
        )
        if member_self is None or receipt.member_id != member_self.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Members may download only their own receipts.",
            )

    ap = db.scalar(select(ApprovedPayment).where(ApprovedPayment.id == receipt.approved_payment_id))
    member = db.scalar(select(MemberProfile).where(MemberProfile.id == receipt.member_id))
    org = db.scalar(select(Organisation).where(Organisation.id == ctx.organisation.id))
    profile = db.scalar(
        select(CompanyProfile).where(CompanyProfile.organisation_id == ctx.organisation.id)
    )
    allocs = _fetch_approved_allocations(db, receipt.approved_payment_id)

    pdf_data = ReceiptPdfData(
        company_name=org.name if org else ctx.organisation.name,
        company_legal_name=profile.legal_name if profile else ctx.organisation.name,
        company_reg_number=profile.registration_number if profile else None,
        company_contact_phone=profile.contact_phone if profile else None,
        receipt_number=receipt.receipt_number,
        verification_code=receipt.verification_code,
        status=receipt.status.value,
        cancellation_reason=receipt.cancellation_reason,
        member_code=member.member_code if member else "",
        member_name=member.full_name if member else "",
        member_mobile=member.mobile_number if member else "",
        payment_mode=ap.payment_mode.value if ap else "CASH",
        amount_inr=receipt.amount_inr,
        transaction_date=ap.transaction_date if ap else receipt.issued_at.date(),
        approved_at=receipt.issued_at,
        external_transaction_ref=ap.external_transaction_ref if ap else None,
        provisional_ack_number=ap.provisional_ack_number if ap else None,
        allocations=[
            ReceiptAllocationLine(
                scheme_code=a.scheme_code,
                scheme_name=a.scheme_name,
                ticket_number=a.ticket_number,
                instalment_number=a.instalment_number,
                due_date=a.due_date,
                allocated_amount_inr=a.allocated_amount_inr,
            )
            for a in allocs
        ],
    )
    pdf_bytes = build_receipt_pdf_bytes(pdf_data)
    return pdf_bytes, f"{receipt.receipt_number}.pdf"
