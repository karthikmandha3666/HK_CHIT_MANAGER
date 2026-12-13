"""Service layer for Phase 4 payment submissions, due allocations, and private proofs."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.tenancy import TenantContext
from app.models.directory import AgentProfile, MemberProfile
from app.models.enums import (
    AgentStatus,
    DueStatus,
    MemberStatus,
    PaymentMode,
    SubmissionStatus,
    SubmittedByRole,
)
from app.models.payment import (
    PaymentProofFile,
    PaymentSubmission,
    PaymentSubmissionAllocation,
)
from app.models.scheme import ChitScheme, SchemeSubscription, SubscriptionDue
from app.schemas.payment import (
    PaymentAllocationOut,
    PaymentProofFileOut,
    PaymentSubmissionCreateIn,
    PaymentSubmissionListOut,
    PaymentSubmissionOut,
    ProvisionalAckOut,
    SubmittableDueOut,
)
from app.services.audit_service import record_audit_event
from app.services.storage_service import (
    delete_private_proof,
    read_private_proof,
    save_private_proof,
    validate_proof_upload,
)

ACTIVE_ALLOCATION_STATUSES = (
    SubmissionStatus.SUBMITTED,
    SubmissionStatus.UNDER_VERIFICATION,
    SubmissionStatus.APPROVED,
)
PROVISIONAL_CASH_DISCLAIMER = (
    "PROVISIONAL ACKNOWLEDGEMENT ONLY — NOT A FINAL RECEIPT. "
    "Cash collected by an agent awaits independent Company Admin verification."
)


def _generate_ref(prefix: str) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    return f"{prefix}-{stamp}-{uuid.uuid4().hex[:6].upper()}"


def _get_active_member_for_user(db: Session, ctx: TenantContext) -> MemberProfile:
    member = db.scalar(
        select(MemberProfile).where(
            MemberProfile.organisation_id == ctx.organisation.id,
            MemberProfile.user_id == ctx.user.id,
        )
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active member profile not found in this organisation.",
        )
    if member.status != MemberStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive or suspended members cannot submit payments.",
        )
    return member


def _get_active_agent_for_user(db: Session, ctx: TenantContext) -> AgentProfile:
    agent = db.scalar(
        select(AgentProfile).where(
            AgentProfile.organisation_id == ctx.organisation.id,
            AgentProfile.user_id == ctx.user.id,
        )
    )
    if agent is None or agent.status != AgentStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active collection agent profile is required.",
        )
    return agent


def _get_due_allocation_totals(
    db: Session, organisation_id: uuid.UUID, due_ids: list[uuid.UUID]
) -> tuple[dict[uuid.UUID, Decimal], dict[uuid.UUID, Decimal]]:
    """Return ({due_id: pending_submitted_inr}, {due_id: approved_paid_inr})."""
    if not due_ids:
        return {}, {}
    rows = db.execute(
        select(
            PaymentSubmissionAllocation.subscription_due_id,
            PaymentSubmission.status,
            func.coalesce(func.sum(PaymentSubmissionAllocation.allocated_amount_inr), 0),
        )
        .join(
            PaymentSubmission,
            PaymentSubmission.id == PaymentSubmissionAllocation.payment_submission_id,
        )
        .where(
            PaymentSubmissionAllocation.organisation_id == organisation_id,
            PaymentSubmissionAllocation.subscription_due_id.in_(due_ids),
            PaymentSubmission.status.in_(ACTIVE_ALLOCATION_STATUSES),
        )
        .group_by(PaymentSubmissionAllocation.subscription_due_id, PaymentSubmission.status)
    ).all()

    pending: dict[uuid.UUID, Decimal] = {}
    approved: dict[uuid.UUID, Decimal] = {}
    for due_id, sub_status, total in rows:
        amount = Decimal(total).quantize(Decimal("0.01"))
        if sub_status == SubmissionStatus.APPROVED:
            approved[due_id] = approved.get(due_id, Decimal("0.00")) + amount
        else:
            pending[due_id] = pending.get(due_id, Decimal("0.00")) + amount
    return pending, approved


def _serialize_submission(
    db: Session, sub: PaymentSubmission, *, download_prefix: str = "/api/v1/payments/proofs"
) -> PaymentSubmissionOut:
    member = db.scalar(select(MemberProfile).where(MemberProfile.id == sub.member_id))
    agent = (
        db.scalar(select(AgentProfile).where(AgentProfile.id == sub.collected_by_agent_id))
        if sub.collected_by_agent_id
        else None
    )
    alloc_rows = db.execute(
        select(PaymentSubmissionAllocation, SubscriptionDue, SchemeSubscription, ChitScheme)
        .join(
            SubscriptionDue,
            SubscriptionDue.id == PaymentSubmissionAllocation.subscription_due_id,
        )
        .join(SchemeSubscription, SchemeSubscription.id == SubscriptionDue.subscription_id)
        .join(ChitScheme, ChitScheme.id == SubscriptionDue.scheme_id)
        .where(PaymentSubmissionAllocation.payment_submission_id == sub.id)
        .order_by(SubscriptionDue.instalment_number.asc())
    ).all()
    allocations_out = [
        PaymentAllocationOut(
            id=alloc.id,
            subscription_due_id=due.id,
            scheme_id=scheme.id,
            scheme_code=scheme.scheme_code,
            scheme_name=scheme.name,
            ticket_number=ticket.ticket_number,
            instalment_number=due.instalment_number,
            due_date=due.due_date,
            allocated_amount_inr=alloc.allocated_amount_inr,
        )
        for alloc, due, ticket, scheme in alloc_rows
    ]

    proofs = list(
        db.scalars(
            select(PaymentProofFile)
            .where(PaymentProofFile.payment_submission_id == sub.id)
            .order_by(PaymentProofFile.created_at.asc())
        )
    )
    proofs_out = [
        PaymentProofFileOut(
            id=pf.id,
            original_filename=pf.original_filename,
            content_type=pf.content_type,
            size_bytes=pf.size_bytes,
            sha256_hex=pf.sha256_hex,
            download_path=f"{download_prefix}/{pf.id}/download",
            created_at=pf.created_at,
        )
        for pf in proofs
    ]

    return PaymentSubmissionOut(
        id=sub.id,
        organisation_id=sub.organisation_id,
        member_id=sub.member_id,
        member_code=member.member_code if member else "",
        member_name=member.full_name if member else "",
        collected_by_agent_id=sub.collected_by_agent_id,
        collected_by_agent_name=agent.full_name if agent else None,
        submitted_by_user_id=sub.submitted_by_user_id,
        submitted_by_role=sub.submitted_by_role,
        idempotency_key=sub.idempotency_key,
        submission_reference=sub.submission_reference,
        payment_mode=sub.payment_mode,
        amount_inr=sub.amount_inr,
        transaction_date=sub.transaction_date,
        external_transaction_ref=sub.external_transaction_ref,
        bank_name=sub.bank_name,
        notes=sub.notes,
        status=sub.status,
        provisional_acknowledgement=ProvisionalAckOut(
            issued=sub.provisional_ack_issued,
            provisional_ack_number=sub.provisional_ack_number,
            disclaimer=PROVISIONAL_CASH_DISCLAIMER if sub.provisional_ack_issued else None,
        ),
        is_proof_required=sub.is_proof_required,
        verification_started_at=sub.verification_started_at,
        rejection_reason=sub.rejection_reason,
        allocations=allocations_out,
        proof_files=proofs_out,
        created_at=sub.created_at,
        updated_at=sub.updated_at,
    )


def _list_submittable_dues(
    db: Session, organisation_id: uuid.UUID, member_id: uuid.UUID
) -> list[SubmittableDueOut]:
    rows = db.execute(
        select(SubscriptionDue, SchemeSubscription, ChitScheme)
        .join(SchemeSubscription, SchemeSubscription.id == SubscriptionDue.subscription_id)
        .join(ChitScheme, ChitScheme.id == SubscriptionDue.scheme_id)
        .where(
            SubscriptionDue.organisation_id == organisation_id,
            SubscriptionDue.member_id == member_id,
            SubscriptionDue.status.notin_((DueStatus.WAIVED, DueStatus.CANCELLED)),
        )
        .order_by(SubscriptionDue.due_date.asc(), SubscriptionDue.instalment_number.asc())
    ).all()

    due_ids = [due.id for due, _, _ in rows]
    pending_map, approved_map = _get_due_allocation_totals(db, organisation_id, due_ids)

    out: list[SubmittableDueOut] = []
    for due, sub, scheme in rows:
        pending_amt = pending_map.get(due.id, Decimal("0.00"))
        approved_amt = approved_map.get(due.id, Decimal("0.00"))
        remaining = max(
            Decimal("0.00"),
            (due.amount_due_inr - pending_amt - approved_amt).quantize(Decimal("0.01")),
        )
        out.append(
            SubmittableDueOut(
                subscription_due_id=due.id,
                scheme_id=scheme.id,
                scheme_code=scheme.scheme_code,
                scheme_name=scheme.name,
                subscription_id=sub.id,
                ticket_number=sub.ticket_number,
                instalment_number=due.instalment_number,
                due_date=due.due_date,
                amount_due_inr=due.amount_due_inr,
                due_status=due.status,
                submitted_pending_inr=pending_amt,
                approved_paid_inr=approved_amt,
                remaining_submittable_inr=remaining,
            )
        )
    return out


def list_member_submittable_dues(db: Session, *, ctx: TenantContext) -> list[SubmittableDueOut]:
    """List own dues with active submitted/remaining balances for Member payment submission."""
    member = _get_active_member_for_user(db, ctx)
    return _list_submittable_dues(db, ctx.organisation.id, member.id)


def list_agent_member_submittable_dues(
    db: Session, *, ctx: TenantContext, member_id: uuid.UUID
) -> list[SubmittableDueOut]:
    """List submittable dues for a collection agent's assigned member; reject unassigned."""
    agent = _get_active_agent_for_user(db, ctx)
    member = db.scalar(
        select(MemberProfile).where(
            MemberProfile.id == member_id,
            MemberProfile.organisation_id == ctx.organisation.id,
        )
    )
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")
    if member.assigned_agent_id != agent.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agents can only view dues for members assigned to them.",
        )
    return _list_submittable_dues(db, ctx.organisation.id, member.id)


def create_payment_submission(
    db: Session,
    *,
    settings: Settings,
    ctx: TenantContext,
    payload: PaymentSubmissionCreateIn,
    actor_role: SubmittedByRole,
    proof_upload: tuple[bytes, str | None, str | None] | None = None,
) -> tuple[PaymentSubmissionOut, bool]:
    """Create a Phase 4 payment submission atomically. Returns (out, created_new)."""
    if actor_role == SubmittedByRole.MEMBER:
        member = _get_active_member_for_user(db, ctx)
        if payload.member_id is not None and payload.member_id != member.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Members cannot submit payments for another member.",
            )
        if payload.payment_mode == PaymentMode.CASH:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Members cannot record cash collection directly. Contact your collection agent."
                ),
            )
        agent_id: uuid.UUID | None = None
    else:
        agent = _get_active_agent_for_user(db, ctx)
        if payload.member_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="member_id is required when an agent records a collection.",
            )
        member = db.scalar(
            select(MemberProfile).where(
                MemberProfile.id == payload.member_id,
                MemberProfile.organisation_id == ctx.organisation.id,
            )
        )
        if member is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")
        if member.assigned_agent_id != agent.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agents can only submit collections for members assigned to them.",
            )
        if member.status != MemberStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot record collection for an inactive or suspended member.",
            )
        agent_id = agent.id

    idem_key = payload.idempotency_key.strip()
    existing_idem = db.scalar(
        select(PaymentSubmission).where(
            PaymentSubmission.organisation_id == ctx.organisation.id,
            PaymentSubmission.submitted_by_user_id == ctx.user.id,
            PaymentSubmission.idempotency_key == idem_key,
        )
    )
    norm_ref = (
        payload.external_transaction_ref.strip() if payload.external_transaction_ref else None
    )
    if existing_idem is not None:
        existing_allocs = {
            (a.subscription_due_id, a.allocated_amount_inr)
            for a in db.scalars(
                select(PaymentSubmissionAllocation).where(
                    PaymentSubmissionAllocation.payment_submission_id == existing_idem.id
                )
            )
        }
        incoming_allocs = {
            (a.subscription_due_id, a.allocated_amount_inr.quantize(Decimal("0.01")))
            for a in payload.allocations
        }
        same_payload = (
            existing_idem.member_id == member.id
            and existing_idem.payment_mode == payload.payment_mode
            and existing_idem.amount_inr == payload.amount_inr.quantize(Decimal("0.01"))
            and (existing_idem.external_transaction_ref or "").lower() == (norm_ref or "").lower()
            and existing_allocs == incoming_allocs
        )
        if not same_payload:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency key already used with different payment details.",
            )
        return _serialize_submission(db, existing_idem), False

    if payload.payment_mode == PaymentMode.UPI and proof_upload is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="UPI payment submissions require a payment screenshot or PDF proof.",
        )

    validated_proof: tuple[str, str, str, bytes] | None = None
    if proof_upload is not None:
        raw_bytes, declared_mime, orig_filename = proof_upload
        safe_name, mime, ext = validate_proof_upload(
            raw_bytes,
            declared_content_type=declared_mime,
            original_filename=orig_filename,
            max_bytes=settings.MAX_PROOF_UPLOAD_BYTES,
        )
        validated_proof = (safe_name, mime, ext, raw_bytes)

    if payload.payment_mode in (PaymentMode.UPI, PaymentMode.BANK_TRANSFER) and norm_ref:
        dup_ref = db.scalar(
            select(PaymentSubmission).where(
                PaymentSubmission.organisation_id == ctx.organisation.id,
                PaymentSubmission.payment_mode == payload.payment_mode,
                func.lower(PaymentSubmission.external_transaction_ref) == norm_ref.lower(),
                PaymentSubmission.status.notin_(
                    (SubmissionStatus.REJECTED, SubmissionStatus.REVERSED)
                ),
            )
        )
        if dup_ref is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Duplicate transaction reference '{norm_ref}' already submitted "
                    f"({dup_ref.submission_reference})."
                ),
            )

    due_ids = sorted({a.subscription_due_id for a in payload.allocations})
    # Acquire transaction-scoped advisory locks per target due (preserves read-only RLS on dues).
    for due_id in due_ids:
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:due_key, 0))"),
            {"due_key": str(due_id)},
        )
    locked_dues = list(
        db.scalars(
            select(SubscriptionDue)
            .where(
                SubscriptionDue.organisation_id == ctx.organisation.id,
                SubscriptionDue.id.in_(due_ids),
            )
            .order_by(SubscriptionDue.id.asc())
        )
    )
    dues_by_id = {d.id: d for d in locked_dues}
    if len(dues_by_id) != len(due_ids):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or more selected instalment dues do not exist in this company.",
        )

    pending_map, approved_map = _get_due_allocation_totals(db, ctx.organisation.id, due_ids)
    for alloc in payload.allocations:
        due = dues_by_id[alloc.subscription_due_id]
        if due.member_id != member.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot allocate payment to another member's instalment due.",
            )
        if due.status in (DueStatus.WAIVED, DueStatus.CANCELLED, DueStatus.APPROVED):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Instalment #{due.instalment_number} is {due.status.value} and not payable."
                ),
            )
        active_total = pending_map.get(due.id, Decimal("0.00")) + approved_map.get(
            due.id, Decimal("0.00")
        )
        remaining = (due.amount_due_inr - active_total).quantize(Decimal("0.01"))
        alloc_amt = alloc.allocated_amount_inr.quantize(Decimal("0.01"))
        if alloc_amt > remaining:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Allocation {alloc_amt:.2f} exceeds remaining submittable balance "
                    f"{remaining:.2f} for instalment #{due.instalment_number}."
                ),
            )

    is_cash = payload.payment_mode == PaymentMode.CASH
    submission_ref = _generate_ref("PAY")
    prov_ack_num = _generate_ref("PROV") if is_cash else None

    submission = PaymentSubmission(
        organisation_id=ctx.organisation.id,
        member_id=member.id,
        collected_by_agent_id=agent_id,
        submitted_by_user_id=ctx.user.id,
        submitted_by_role=actor_role,
        idempotency_key=idem_key,
        submission_reference=submission_ref,
        payment_mode=payload.payment_mode,
        amount_inr=payload.amount_inr.quantize(Decimal("0.01")),
        transaction_date=payload.transaction_date,
        external_transaction_ref=norm_ref,
        bank_name=payload.bank_name.strip() if payload.bank_name else None,
        notes=payload.notes.strip() if payload.notes else None,
        status=SubmissionStatus.SUBMITTED,
        provisional_ack_issued=is_cash,
        provisional_ack_number=prov_ack_num,
        is_proof_required=(payload.payment_mode == PaymentMode.UPI),
    )

    saved_storage_key: str | None = None
    try:
        db.add(submission)
        db.flush()

        for alloc in payload.allocations:
            due = dues_by_id[alloc.subscription_due_id]
            db.add(
                PaymentSubmissionAllocation(
                    organisation_id=ctx.organisation.id,
                    payment_submission_id=submission.id,
                    subscription_due_id=due.id,
                    scheme_id=due.scheme_id,
                    allocated_amount_inr=alloc.allocated_amount_inr.quantize(Decimal("0.01")),
                )
            )

        if validated_proof is not None:
            safe_name, mime, ext, raw_bytes = validated_proof
            saved_storage_key, sha256_hex = save_private_proof(
                settings,
                organisation_id=ctx.organisation.id,
                raw=raw_bytes,
                ext=ext,
            )
            db.add(
                PaymentProofFile(
                    organisation_id=ctx.organisation.id,
                    payment_submission_id=submission.id,
                    member_id=member.id,
                    uploaded_by_user_id=ctx.user.id,
                    storage_key=saved_storage_key,
                    original_filename=safe_name,
                    content_type=mime,
                    size_bytes=len(raw_bytes),
                    sha256_hex=sha256_hex,
                )
            )

        record_audit_event(
            db,
            event_type="PAYMENT_SUBMISSION_CREATED",
            organisation_id=ctx.organisation.id,
            actor_user_id=ctx.user.id,
            actor_role=ctx.membership.role.value,
            resource_type="payment_submission",
            resource_id=str(submission.id),
            details={
                "submission_reference": submission_ref,
                "payment_mode": payload.payment_mode.value,
                "amount_inr": f"{submission.amount_inr:.2f}",
                "member_id": str(member.id),
                "provisional_ack_number": prov_ack_num,
                "has_proof": validated_proof is not None,
            },
            ip_address=ctx.ip_address,
        )
        db.flush()
        out = _serialize_submission(db, submission)
        db.commit()
        return out, True
    except IntegrityError as exc:
        db.rollback()
        if saved_storage_key:
            delete_private_proof(settings, saved_storage_key)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate payment submission or transaction reference.",
        ) from exc
    except Exception:
        db.rollback()
        if saved_storage_key:
            delete_private_proof(settings, saved_storage_key)
        raise


def attach_proof_file(
    db: Session,
    *,
    settings: Settings,
    ctx: TenantContext,
    submission_id: uuid.UUID,
    proof_upload: tuple[bytes, str | None, str | None],
) -> PaymentSubmissionOut:
    """Upload additional proof file to an open submission owned by member or recorded by agent."""
    sub = db.scalar(
        select(PaymentSubmission).where(
            PaymentSubmission.id == submission_id,
            PaymentSubmission.organisation_id == ctx.organisation.id,
        )
    )
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment submission not found."
        )
    if sub.submitted_by_user_id != ctx.user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the original submitter may attach proof evidence to this submission.",
        )
    if sub.status not in (SubmissionStatus.SUBMITTED, SubmissionStatus.UNDER_VERIFICATION):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot upload proof when submission status is {sub.status.value}.",
        )

    raw_bytes, declared_mime, orig_filename = proof_upload
    safe_name, mime, ext = validate_proof_upload(
        raw_bytes,
        declared_content_type=declared_mime,
        original_filename=orig_filename,
        max_bytes=settings.MAX_PROOF_UPLOAD_BYTES,
    )
    saved_key: str | None = None
    try:
        saved_key, sha256_hex = save_private_proof(
            settings,
            organisation_id=ctx.organisation.id,
            raw=raw_bytes,
            ext=ext,
        )
        db.add(
            PaymentProofFile(
                organisation_id=ctx.organisation.id,
                payment_submission_id=sub.id,
                member_id=sub.member_id,
                uploaded_by_user_id=ctx.user.id,
                storage_key=saved_key,
                original_filename=safe_name,
                content_type=mime,
                size_bytes=len(raw_bytes),
                sha256_hex=sha256_hex,
            )
        )
        record_audit_event(
            db,
            event_type="PAYMENT_PROOF_UPLOADED",
            organisation_id=ctx.organisation.id,
            actor_user_id=ctx.user.id,
            actor_role=ctx.membership.role.value,
            resource_type="payment_submission",
            resource_id=str(sub.id),
            details={"filename": safe_name, "content_type": mime, "size_bytes": len(raw_bytes)},
            ip_address=ctx.ip_address,
        )
        db.flush()
        out = _serialize_submission(db, sub)
        db.commit()
        return out
    except Exception:
        db.rollback()
        if saved_key:
            delete_private_proof(settings, saved_key)
        raise


def list_submissions_for_member(
    db: Session,
    *,
    ctx: TenantContext,
    status_filter: SubmissionStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaymentSubmissionListOut:
    """List payment submissions belonging strictly to the authenticated member."""
    member = _get_active_member_for_user(db, ctx)
    filters = [
        PaymentSubmission.organisation_id == ctx.organisation.id,
        PaymentSubmission.member_id == member.id,
    ]
    if status_filter is not None:
        filters.append(PaymentSubmission.status == status_filter)
    total = int(db.scalar(select(func.count(PaymentSubmission.id)).where(*filters)) or 0)
    rows = list(
        db.scalars(
            select(PaymentSubmission)
            .where(*filters)
            .order_by(PaymentSubmission.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return PaymentSubmissionListOut(
        items=[_serialize_submission(db, r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def list_submissions_for_agent(
    db: Session,
    *,
    ctx: TenantContext,
    member_id: uuid.UUID | None = None,
    status_filter: SubmissionStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaymentSubmissionListOut:
    """List payment submissions for members assigned to the authenticated agent."""
    agent = _get_active_agent_for_user(db, ctx)
    assigned_member_ids = select(MemberProfile.id).where(
        MemberProfile.organisation_id == ctx.organisation.id,
        MemberProfile.assigned_agent_id == agent.id,
    )
    filters = [
        PaymentSubmission.organisation_id == ctx.organisation.id,
        PaymentSubmission.member_id.in_(assigned_member_ids),
    ]
    if member_id is not None:
        assigned = db.scalar(
            select(MemberProfile).where(
                MemberProfile.id == member_id,
                MemberProfile.organisation_id == ctx.organisation.id,
                MemberProfile.assigned_agent_id == agent.id,
            )
        )
        if assigned is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agents can only view submissions for assigned members.",
            )
        filters.append(PaymentSubmission.member_id == member_id)
    if status_filter is not None:
        filters.append(PaymentSubmission.status == status_filter)

    total = int(db.scalar(select(func.count(PaymentSubmission.id)).where(*filters)) or 0)
    rows = list(
        db.scalars(
            select(PaymentSubmission)
            .where(*filters)
            .order_by(PaymentSubmission.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return PaymentSubmissionListOut(
        items=[_serialize_submission(db, r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def list_submissions_for_company(
    db: Session,
    *,
    ctx: TenantContext,
    status_filter: SubmissionStatus | None = None,
    payment_mode: PaymentMode | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaymentSubmissionListOut:
    """List submitted payments in the active company (read/triage only; approval is Phase 5)."""
    filters = [PaymentSubmission.organisation_id == ctx.organisation.id]
    if status_filter is not None:
        filters.append(PaymentSubmission.status == status_filter)
    if payment_mode is not None:
        filters.append(PaymentSubmission.payment_mode == payment_mode)

    total = int(db.scalar(select(func.count(PaymentSubmission.id)).where(*filters)) or 0)
    rows = list(
        db.scalars(
            select(PaymentSubmission)
            .where(*filters)
            .order_by(PaymentSubmission.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return PaymentSubmissionListOut(
        items=[_serialize_submission(db, r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_submission_detail_scoped(
    db: Session, *, ctx: TenantContext, submission_id: uuid.UUID
) -> PaymentSubmissionOut:
    """Return submission details enforcing strict member / assigned-agent / admin scope."""
    sub = db.scalar(
        select(PaymentSubmission).where(
            PaymentSubmission.id == submission_id,
            PaymentSubmission.organisation_id == ctx.organisation.id,
        )
    )
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment submission not found."
        )
    role_val = ctx.membership.role.value
    if role_val == "MEMBER":
        member = _get_active_member_for_user(db, ctx)
        if sub.member_id != member.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Members may inspect only their own payment submissions.",
            )
    elif role_val == "COLLECTION_AGENT":
        agent = _get_active_agent_for_user(db, ctx)
        member = db.scalar(
            select(MemberProfile).where(
                MemberProfile.id == sub.member_id,
                MemberProfile.organisation_id == ctx.organisation.id,
            )
        )
        if member is None or member.assigned_agent_id != agent.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agents may inspect submissions only for assigned members.",
            )
    return _serialize_submission(db, sub)


def mark_submission_under_verification(
    db: Session, *, ctx: TenantContext, submission_id: uuid.UUID
) -> PaymentSubmissionOut:
    """Company Admin marks a SUBMITTED entry UNDER_VERIFICATION (no approval in Phase 4)."""
    sub = db.scalar(
        select(PaymentSubmission)
        .where(
            PaymentSubmission.id == submission_id,
            PaymentSubmission.organisation_id == ctx.organisation.id,
        )
        .with_for_update()
    )
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment submission not found."
        )
    if sub.status != SubmissionStatus.SUBMITTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only SUBMITTED entries can transition to UNDER_VERIFICATION "
                f"(current: {sub.status.value})."
            ),
        )
    sub.status = SubmissionStatus.UNDER_VERIFICATION
    sub.verification_started_at = datetime.now(UTC)
    sub.verification_started_by_user_id = ctx.user.id

    record_audit_event(
        db,
        event_type="PAYMENT_SUBMISSION_UNDER_VERIFICATION",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="payment_submission",
        resource_id=str(sub.id),
        details={"submission_reference": sub.submission_reference},
        ip_address=ctx.ip_address,
    )
    db.flush()
    out = _serialize_submission(db, sub)
    db.commit()
    return out


def download_private_proof(
    db: Session, *, settings: Settings, ctx: TenantContext, proof_id: uuid.UUID
) -> tuple[bytes, str, str]:
    """Authorize proof access strictly by tenant and role, then return (bytes, mime, filename)."""
    proof = db.scalar(
        select(PaymentProofFile).where(
            PaymentProofFile.id == proof_id,
            PaymentProofFile.organisation_id == ctx.organisation.id,
        )
    )
    if proof is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment proof file not found."
        )

    role_val = ctx.membership.role.value
    if role_val == "MEMBER":
        member = _get_active_member_for_user(db, ctx)
        if proof.member_id != member.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Members may download only their own payment proofs.",
            )
    elif role_val == "COLLECTION_AGENT":
        agent = _get_active_agent_for_user(db, ctx)
        member = db.scalar(
            select(MemberProfile).where(
                MemberProfile.id == proof.member_id,
                MemberProfile.organisation_id == ctx.organisation.id,
            )
        )
        if member is None or member.assigned_agent_id != agent.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agents may download proofs only for assigned members.",
            )

    raw_bytes = read_private_proof(settings, proof.storage_key)
    record_audit_event(
        db,
        event_type="PAYMENT_PROOF_DOWNLOADED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="payment_proof_file",
        resource_id=str(proof.id),
        details={"submission_id": str(proof.payment_submission_id)},
        ip_address=ctx.ip_address,
    )
    db.commit()
    return raw_bytes, proof.content_type, proof.original_filename
