"""Service layer for Phase 7 agent cash handovers, discrepancies, and bank reconciliation."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.tenancy import TenantContext
from app.models.directory import AgentProfile, MemberProfile
from app.models.enums import (
    AgentStatus,
    CashHandoverStatus,
    DiscrepancyStatus,
    DiscrepancyType,
    OrganisationRole,
    PaymentMode,
    SettlementStatus,
    SubmissionStatus,
)
from app.models.ledger import ApprovedPayment, PaymentReceipt
from app.models.organisation import OrganisationBranch
from app.models.payment import PaymentSubmission
from app.models.reconciliation import (
    AgentCashHandover,
    BankReconciliation,
    CashDiscrepancy,
    CashDiscrepancyHistory,
    CashHandoverItem,
)
from app.schemas.reconciliation import (
    BankReconcileCreateIn,
    BankReconciliationOut,
    CashDiscrepancyHistoryOut,
    CashDiscrepancyListOut,
    CashDiscrepancyOut,
    CashHandoverCreateIn,
    CashHandoverItemOut,
    CashHandoverListOut,
    CashHandoverOut,
    CashHandoverVerifyIn,
    DiscrepancyUpdateIn,
    EligibleCashSlipOut,
    SettlementTrackingListOut,
    SettlementTrackingRowOut,
)
from app.services.audit_service import record_audit_event


def _gen_ref(prefix: str) -> str:
    return f"{prefix}-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _resolve_agent_self(db: Session, ctx: TenantContext) -> AgentProfile:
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


def _serialize_handover(db: Session, handover: AgentCashHandover) -> CashHandoverOut:
    agent = db.scalar(select(AgentProfile).where(AgentProfile.id == handover.agent_id))
    branch = (
        db.scalar(select(OrganisationBranch).where(OrganisationBranch.id == handover.branch_id))
        if handover.branch_id
        else None
    )
    rows = db.execute(
        select(CashHandoverItem, PaymentSubmission, MemberProfile)
        .join(PaymentSubmission, PaymentSubmission.id == CashHandoverItem.payment_submission_id)
        .join(MemberProfile, MemberProfile.id == PaymentSubmission.member_id)
        .where(CashHandoverItem.cash_handover_id == handover.id)
        .order_by(PaymentSubmission.transaction_date.asc(), PaymentSubmission.created_at.asc())
    ).all()
    items_out = [
        CashHandoverItemOut(
            id=item.id,
            payment_submission_id=sub.id,
            submission_reference=sub.submission_reference,
            provisional_ack_number=sub.provisional_ack_number,
            member_code=member.member_code,
            member_name=member.full_name,
            amount_inr=item.amount_inr,
            transaction_date=sub.transaction_date,
            submission_status=sub.status,
            is_active=item.is_active,
        )
        for item, sub, member in rows
    ]
    return CashHandoverOut(
        id=handover.id,
        organisation_id=handover.organisation_id,
        agent_id=handover.agent_id,
        agent_code=agent.agent_code if agent else "",
        agent_name=agent.full_name if agent else "",
        branch_id=handover.branch_id,
        branch_name=branch.name if branch else None,
        handover_reference=handover.handover_reference,
        handover_mode=handover.handover_mode,
        handover_date=handover.handover_date,
        expected_total_inr=handover.expected_total_inr,
        reported_total_inr=handover.reported_total_inr,
        verified_total_inr=handover.verified_total_inr,
        status=handover.status,
        agent_notes=handover.agent_notes,
        verification_remarks=handover.verification_remarks,
        verified_by_user_id=handover.verified_by_user_id,
        verified_at=handover.verified_at,
        items=items_out,
        created_at=handover.created_at,
    )


def _serialize_discrepancy(db: Session, disc: CashDiscrepancy) -> CashDiscrepancyOut:
    handover = db.scalar(
        select(AgentCashHandover).where(AgentCashHandover.id == disc.cash_handover_id)
    )
    agent = db.scalar(select(AgentProfile).where(AgentProfile.id == disc.agent_id))
    hist = list(
        db.scalars(
            select(CashDiscrepancyHistory)
            .where(CashDiscrepancyHistory.cash_discrepancy_id == disc.id)
            .order_by(CashDiscrepancyHistory.acted_at.asc())
        )
    )
    return CashDiscrepancyOut(
        id=disc.id,
        organisation_id=disc.organisation_id,
        cash_handover_id=disc.cash_handover_id,
        handover_reference=handover.handover_reference if handover else "",
        agent_id=disc.agent_id,
        agent_code=agent.agent_code if agent else "",
        agent_name=agent.full_name if agent else "",
        discrepancy_reference=disc.discrepancy_reference,
        expected_amount_inr=disc.expected_amount_inr,
        actual_amount_inr=disc.actual_amount_inr,
        variance_amount_inr=disc.variance_amount_inr,
        discrepancy_type=disc.discrepancy_type,
        status=disc.status,
        reason=disc.reason,
        resolution_notes=disc.resolution_notes,
        resolved_by_user_id=disc.resolved_by_user_id,
        resolved_at=disc.resolved_at,
        history=[
            CashDiscrepancyHistoryOut(
                id=h.id,
                action=h.action,
                previous_status=h.previous_status,
                new_status=h.new_status,
                notes=h.notes,
                acted_by_user_id=h.acted_by_user_id,
                acted_at=h.acted_at,
            )
            for h in hist
        ],
        created_at=disc.created_at,
    )


def _serialize_bank_reconciliation(br: BankReconciliation) -> BankReconciliationOut:
    return BankReconciliationOut(
        id=br.id,
        organisation_id=br.organisation_id,
        approved_payment_id=br.approved_payment_id,
        branch_id=br.branch_id,
        reconciliation_reference=br.reconciliation_reference,
        bank_statement_ref=br.bank_statement_ref,
        bank_account_label=br.bank_account_label,
        settled_amount_inr=br.settled_amount_inr,
        settled_date=br.settled_date,
        settlement_status=br.settlement_status,
        remarks=br.remarks,
        reconciled_by_user_id=br.reconciled_by_user_id,
        reconciled_at=br.reconciled_at,
    )


def list_eligible_cash_slips(
    db: Session,
    ctx: TenantContext,
    *,
    agent_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
) -> list[EligibleCashSlipOut]:
    """List agent CASH submissions not currently tied to an active handover batch."""
    active_sub_ids = select(CashHandoverItem.payment_submission_id).where(
        CashHandoverItem.organisation_id == ctx.organisation.id,
        CashHandoverItem.is_active.is_(True),
    )
    stmt = (
        select(PaymentSubmission, MemberProfile, AgentProfile, OrganisationBranch)
        .join(MemberProfile, MemberProfile.id == PaymentSubmission.member_id)
        .join(AgentProfile, AgentProfile.id == PaymentSubmission.collected_by_agent_id)
        .outerjoin(OrganisationBranch, OrganisationBranch.id == MemberProfile.branch_id)
        .where(
            PaymentSubmission.organisation_id == ctx.organisation.id,
            PaymentSubmission.payment_mode == PaymentMode.CASH,
            PaymentSubmission.status.notin_((SubmissionStatus.REJECTED, SubmissionStatus.REVERSED)),
            PaymentSubmission.id.notin_(active_sub_ids),
        )
    )
    if ctx.membership.role == OrganisationRole.COLLECTION_AGENT:
        own_agent = _resolve_agent_self(db, ctx)
        stmt = stmt.where(PaymentSubmission.collected_by_agent_id == own_agent.id)
    elif agent_id is not None:
        stmt = stmt.where(PaymentSubmission.collected_by_agent_id == agent_id)

    if branch_id is not None:
        stmt = stmt.where(MemberProfile.branch_id == branch_id)

    rows = db.execute(
        stmt.order_by(
            PaymentSubmission.transaction_date.desc(), PaymentSubmission.created_at.desc()
        )
    ).all()
    return [
        EligibleCashSlipOut(
            payment_submission_id=sub.id,
            submission_reference=sub.submission_reference,
            provisional_ack_number=sub.provisional_ack_number,
            member_id=member.id,
            member_code=member.member_code,
            member_name=member.full_name,
            branch_id=member.branch_id,
            branch_name=branch.name if branch else None,
            collected_by_agent_id=agent.id,
            collected_by_agent_name=agent.full_name,
            amount_inr=sub.amount_inr,
            transaction_date=sub.transaction_date,
            status=sub.status,
        )
        for sub, member, agent, branch in rows
    ]


def create_cash_handover(
    db: Session,
    ctx: TenantContext,
    payload: CashHandoverCreateIn,
    *,
    ip_address: str | None = None,
) -> CashHandoverOut:
    """Create a batch handover for un-handed CASH slips with duplicate-item protection."""
    if ctx.membership.role == OrganisationRole.COLLECTION_AGENT:
        agent = _resolve_agent_self(db, ctx)
        if payload.agent_id is not None and payload.agent_id != agent.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Collection agents may submit cash handovers only for themselves.",
            )
    else:
        if payload.agent_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="agent_id is required when Company Admin records a handover.",
            )
        agent = db.scalar(
            select(AgentProfile).where(
                AgentProfile.organisation_id == ctx.organisation.id,
                AgentProfile.id == payload.agent_id,
            )
        )
        if agent is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Collection agent not found."
            )

    branch_id = payload.branch_id or agent.branch_id
    if branch_id is not None:
        branch = db.scalar(
            select(OrganisationBranch).where(
                OrganisationBranch.organisation_id == ctx.organisation.id,
                OrganisationBranch.id == branch_id,
            )
        )
        if branch is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found.")

    for sid in sorted(payload.submission_ids):
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
            {"lock_key": f"handover_sub:{sid}"},
        )

    subs = list(
        db.scalars(
            select(PaymentSubmission)
            .where(
                PaymentSubmission.organisation_id == ctx.organisation.id,
                PaymentSubmission.id.in_(payload.submission_ids),
            )
            .order_by(PaymentSubmission.id.asc())
        )
    )
    if len(subs) != len(payload.submission_ids):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or more requested cash collection submissions were not found.",
        )

    for sub in subs:
        if sub.payment_mode != PaymentMode.CASH:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Submission {sub.submission_reference} is {sub.payment_mode.value}, not CASH."
                ),
            )
        if sub.collected_by_agent_id != agent.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Submission {sub.submission_reference} does not belong to "
                    f"agent {agent.agent_code}."
                ),
            )
        if sub.status in (SubmissionStatus.REJECTED, SubmissionStatus.REVERSED):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot include {sub.status.value} submission {sub.submission_reference}.",
            )

    existing_active = db.scalar(
        select(CashHandoverItem).where(
            CashHandoverItem.organisation_id == ctx.organisation.id,
            CashHandoverItem.payment_submission_id.in_(payload.submission_ids),
            CashHandoverItem.is_active.is_(True),
        )
    )
    if existing_active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Duplicate handover prevented: one or more cash slips are already in an "
                "active handover."
            ),
        )

    expected_total = sum(
        (Decimal(s.amount_inr).quantize(Decimal("0.01")) for s in subs), Decimal("0.00")
    )
    reported_total = Decimal(payload.reported_total_inr).quantize(Decimal("0.01"))

    handover = AgentCashHandover(
        organisation_id=ctx.organisation.id,
        agent_id=agent.id,
        branch_id=branch_id,
        handover_reference=_gen_ref("HND"),
        handover_mode=payload.handover_mode,
        handover_date=payload.handover_date,
        expected_total_inr=expected_total,
        reported_total_inr=reported_total,
        status=CashHandoverStatus.SUBMITTED,
        submitted_by_user_id=ctx.user.id,
        agent_notes=(payload.agent_notes or "").strip() or None,
    )
    db.add(handover)
    db.flush()

    for sub in subs:
        db.add(
            CashHandoverItem(
                organisation_id=ctx.organisation.id,
                cash_handover_id=handover.id,
                payment_submission_id=sub.id,
                amount_inr=sub.amount_inr,
                is_active=True,
            )
        )

    record_audit_event(
        db,
        event_type="CASH_HANDOVER_CREATED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="agent_cash_handover",
        resource_id=str(handover.id),
        details={
            "handover_reference": handover.handover_reference,
            "agent_code": agent.agent_code,
            "items_count": len(subs),
            "expected_total_inr": str(expected_total),
            "reported_total_inr": str(reported_total),
        },
        ip_address=ip_address,
    )
    db.flush()

    out = _serialize_handover(db, handover)
    db.commit()
    return out


def list_cash_handovers(
    db: Session,
    ctx: TenantContext,
    *,
    status_filter: CashHandoverStatus | None = None,
    branch_id: uuid.UUID | None = None,
    agent_id: uuid.UUID | None = None,
    from_date=None,
    to_date=None,
) -> CashHandoverListOut:
    """List cash handover batches scoped strictly to caller role & tenant."""
    stmt = select(AgentCashHandover).where(AgentCashHandover.organisation_id == ctx.organisation.id)
    if ctx.membership.role == OrganisationRole.COLLECTION_AGENT:
        own_agent = _resolve_agent_self(db, ctx)
        stmt = stmt.where(AgentCashHandover.agent_id == own_agent.id)
    elif agent_id is not None:
        stmt = stmt.where(AgentCashHandover.agent_id == agent_id)

    if status_filter is not None:
        stmt = stmt.where(AgentCashHandover.status == status_filter)
    if branch_id is not None:
        stmt = stmt.where(AgentCashHandover.branch_id == branch_id)
    if from_date is not None:
        stmt = stmt.where(AgentCashHandover.handover_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(AgentCashHandover.handover_date <= to_date)

    rows = list(
        db.scalars(
            stmt.order_by(
                AgentCashHandover.handover_date.desc(), AgentCashHandover.created_at.desc()
            )
        )
    )
    pending_total = Decimal("0.00")
    verified_total = Decimal("0.00")
    for h in rows:
        if h.status == CashHandoverStatus.SUBMITTED:
            pending_total += Decimal(h.expected_total_inr)
        elif h.status in (CashHandoverStatus.VERIFIED, CashHandoverStatus.DISCREPANCY):
            verified_total += Decimal(h.verified_total_inr or h.expected_total_inr)

    return CashHandoverListOut(
        items=[_serialize_handover(db, h) for h in rows],
        total=len(rows),
        pending_total_inr=pending_total.quantize(Decimal("0.01")),
        verified_total_inr=verified_total.quantize(Decimal("0.01")),
    )


def verify_cash_handover(
    db: Session,
    ctx: TenantContext,
    handover_id: uuid.UUID,
    payload: CashHandoverVerifyIn,
    *,
    ip_address: str | None = None,
) -> CashHandoverOut:
    """Company Admin verification of an agent cash handover; records discrepancy if mismatched."""
    handover = db.scalar(
        select(AgentCashHandover)
        .where(
            AgentCashHandover.organisation_id == ctx.organisation.id,
            AgentCashHandover.id == handover_id,
        )
        .with_for_update()
    )
    if handover is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cash handover batch not found."
        )
    if handover.status != CashHandoverStatus.SUBMITTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Handover batch is already in {handover.status.value} status.",
        )

    now = datetime.now(UTC)
    remarks = (payload.verification_remarks or "").strip() or None

    if payload.action == "REJECT":
        handover.status = CashHandoverStatus.REJECTED
        handover.verified_by_user_id = ctx.user.id
        handover.verified_at = now
        handover.verification_remarks = (
            remarks or (payload.discrepancy_reason or "").strip() or None
        )
        items = list(
            db.scalars(
                select(CashHandoverItem)
                .where(CashHandoverItem.cash_handover_id == handover.id)
                .with_for_update()
            )
        )
        for item in items:
            item.is_active = False

        record_audit_event(
            db,
            event_type="CASH_HANDOVER_REJECTED",
            organisation_id=ctx.organisation.id,
            actor_user_id=ctx.user.id,
            actor_role=ctx.membership.role.value,
            resource_type="agent_cash_handover",
            resource_id=str(handover.id),
            details={"handover_reference": handover.handover_reference},
            ip_address=ip_address,
        )
        db.flush()
        out = _serialize_handover(db, handover)
        db.commit()
        return out

    if payload.verified_total_inr is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="verified_total_inr is required when verifying or recording a discrepancy.",
        )

    actual_amt = Decimal(payload.verified_total_inr).quantize(Decimal("0.01"))
    expected_amt = Decimal(handover.expected_total_inr).quantize(Decimal("0.01"))
    handover.verified_total_inr = actual_amt
    handover.verified_by_user_id = ctx.user.id
    handover.verified_at = now
    handover.verification_remarks = remarks

    if actual_amt == expected_amt and payload.action == "VERIFY":
        handover.status = CashHandoverStatus.VERIFIED
        record_audit_event(
            db,
            event_type="CASH_HANDOVER_VERIFIED",
            organisation_id=ctx.organisation.id,
            actor_user_id=ctx.user.id,
            actor_role=ctx.membership.role.value,
            resource_type="agent_cash_handover",
            resource_id=str(handover.id),
            details={
                "handover_reference": handover.handover_reference,
                "verified_total_inr": str(actual_amt),
            },
            ip_address=ip_address,
        )
    else:
        reason = (payload.discrepancy_reason or "").strip()
        if len(reason) < 3:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    "discrepancy_reason (min 3 characters) is required when "
                    "verified cash differs."
                ),
            )
        handover.status = CashHandoverStatus.DISCREPANCY
        variance = (actual_amt - expected_amt).quantize(Decimal("0.01"))
        if variance < Decimal("0.00"):
            disc_type = DiscrepancyType.SHORTAGE
        elif variance > Decimal("0.00"):
            disc_type = DiscrepancyType.EXCESS
        else:
            disc_type = DiscrepancyType.MISMATCH

        disc = CashDiscrepancy(
            organisation_id=ctx.organisation.id,
            cash_handover_id=handover.id,
            agent_id=handover.agent_id,
            discrepancy_reference=_gen_ref("DSC"),
            expected_amount_inr=expected_amt,
            actual_amount_inr=actual_amt,
            variance_amount_inr=variance,
            discrepancy_type=disc_type,
            status=DiscrepancyStatus.OPEN,
            reason=reason,
            recorded_by_user_id=ctx.user.id,
        )
        db.add(disc)
        db.flush()
        db.add(
            CashDiscrepancyHistory(
                organisation_id=ctx.organisation.id,
                cash_discrepancy_id=disc.id,
                action="RECORDED",
                previous_status=None,
                new_status=DiscrepancyStatus.OPEN,
                notes=f"Initial variance {variance:+.2f} INR: {reason}",
                acted_by_user_id=ctx.user.id,
                acted_at=now,
            )
        )
        record_audit_event(
            db,
            event_type="CASH_HANDOVER_DISCREPANCY",
            organisation_id=ctx.organisation.id,
            actor_user_id=ctx.user.id,
            actor_role=ctx.membership.role.value,
            resource_type="cash_discrepancy",
            resource_id=str(disc.id),
            details={
                "handover_reference": handover.handover_reference,
                "discrepancy_reference": disc.discrepancy_reference,
                "variance_amount_inr": str(variance),
                "discrepancy_type": disc_type.value,
            },
            ip_address=ip_address,
        )

    db.flush()
    out = _serialize_handover(db, handover)
    db.commit()
    return out


def list_cash_discrepancies(
    db: Session,
    ctx: TenantContext,
    *,
    status_filter: DiscrepancyStatus | None = None,
) -> CashDiscrepancyListOut:
    """List cash handover discrepancies with full adjustment history."""
    stmt = select(CashDiscrepancy).where(CashDiscrepancy.organisation_id == ctx.organisation.id)
    if status_filter is not None:
        stmt = stmt.where(CashDiscrepancy.status == status_filter)
    rows = list(db.scalars(stmt.order_by(CashDiscrepancy.created_at.desc())))
    open_count = sum(1 for r in rows if r.status == DiscrepancyStatus.OPEN)
    return CashDiscrepancyListOut(
        items=[_serialize_discrepancy(db, r) for r in rows],
        total=len(rows),
        open_count=open_count,
    )


def update_cash_discrepancy(
    db: Session,
    ctx: TenantContext,
    discrepancy_id: uuid.UUID,
    payload: DiscrepancyUpdateIn,
    *,
    ip_address: str | None = None,
) -> CashDiscrepancyOut:
    """Record an adjustment or resolution step while preserving full discrepancy history."""
    disc = db.scalar(
        select(CashDiscrepancy)
        .where(
            CashDiscrepancy.organisation_id == ctx.organisation.id,
            CashDiscrepancy.id == discrepancy_id,
        )
        .with_for_update()
    )
    if disc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cash discrepancy not found."
        )

    now = datetime.now(UTC)
    prev_status = disc.status
    disc.status = payload.status
    disc.resolution_notes = payload.resolution_notes.strip()
    if payload.status in (DiscrepancyStatus.RESOLVED, DiscrepancyStatus.ADJUSTED):
        disc.resolved_by_user_id = ctx.user.id
        disc.resolved_at = now

    db.add(
        CashDiscrepancyHistory(
            organisation_id=ctx.organisation.id,
            cash_discrepancy_id=disc.id,
            action=f"STATUS_{payload.status.value}",
            previous_status=prev_status,
            new_status=payload.status,
            notes=payload.resolution_notes.strip(),
            acted_by_user_id=ctx.user.id,
            acted_at=now,
        )
    )
    record_audit_event(
        db,
        event_type="CASH_DISCREPANCY_UPDATED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="cash_discrepancy",
        resource_id=str(disc.id),
        details={
            "discrepancy_reference": disc.discrepancy_reference,
            "from": prev_status.value,
            "to": payload.status.value,
        },
        ip_address=ip_address,
    )
    db.flush()
    out = _serialize_discrepancy(db, disc)
    db.commit()
    return out


def reconcile_bank_payment(
    db: Session,
    ctx: TenantContext,
    payload: BankReconcileCreateIn,
    *,
    ip_address: str | None = None,
) -> BankReconciliationOut:
    """Reconcile an approved payment once against a bank settlement statement entry."""
    ap = db.scalar(
        select(ApprovedPayment)
        .where(
            ApprovedPayment.organisation_id == ctx.organisation.id,
            ApprovedPayment.id == payload.approved_payment_id,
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
            detail="Reversed approved payments cannot be reconciled as settled.",
        )

    already = db.scalar(
        select(BankReconciliation).where(BankReconciliation.approved_payment_id == ap.id)
    )
    if already is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Payment has already been bank-reconciled under "
                f"{already.reconciliation_reference}."
            ),
        )

    stmt_ref = payload.bank_statement_ref.strip()
    dup_stmt = db.scalar(
        select(BankReconciliation).where(
            BankReconciliation.organisation_id == ctx.organisation.id,
            func.lower(BankReconciliation.bank_statement_ref) == stmt_ref.lower(),
        )
    )
    if dup_stmt is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Bank statement reference '{stmt_ref}' has already been reconciled.",
        )

    settled_amt = Decimal(payload.settled_amount_inr).quantize(Decimal("0.01"))
    approved_amt = Decimal(ap.amount_inr).quantize(Decimal("0.01"))
    if payload.settlement_status == SettlementStatus.SETTLED and settled_amt != approved_amt:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Settled amount INR {settled_amt} must match approved payment INR {approved_amt} "
                "unless marked DISPUTED."
            ),
        )

    member = db.scalar(select(MemberProfile).where(MemberProfile.id == ap.member_id))
    now = datetime.now(UTC)
    br = BankReconciliation(
        organisation_id=ctx.organisation.id,
        approved_payment_id=ap.id,
        branch_id=member.branch_id if member else None,
        reconciliation_reference=_gen_ref("BR"),
        bank_statement_ref=stmt_ref,
        bank_account_label=(payload.bank_account_label or "").strip() or None,
        settled_amount_inr=settled_amt,
        settled_date=payload.settled_date,
        settlement_status=payload.settlement_status,
        remarks=(payload.remarks or "").strip() or None,
        reconciled_by_user_id=ctx.user.id,
        reconciled_at=now,
    )
    db.add(br)
    record_audit_event(
        db,
        event_type="BANK_PAYMENT_RECONCILED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="bank_reconciliation",
        resource_id=str(br.id),
        details={
            "reconciliation_reference": br.reconciliation_reference,
            "approved_payment_id": str(ap.id),
            "bank_statement_ref": stmt_ref,
            "settlement_status": br.settlement_status.value,
            "settled_amount_inr": str(settled_amt),
        },
        ip_address=ip_address,
    )
    db.flush()
    out = _serialize_bank_reconciliation(br)
    db.commit()
    return out


def list_settlement_tracking(
    db: Session,
    ctx: TenantContext,
    *,
    payment_mode: PaymentMode | None = None,
    branch_id: uuid.UUID | None = None,
    from_date=None,
    to_date=None,
    tracking_status: str | None = None,
) -> SettlementTrackingListOut:
    """List all approved payments alongside their bank settlement / cash handover status."""
    stmt = (
        select(
            ApprovedPayment, PaymentSubmission, MemberProfile, OrganisationBranch, PaymentReceipt
        )
        .join(PaymentSubmission, PaymentSubmission.id == ApprovedPayment.payment_submission_id)
        .join(MemberProfile, MemberProfile.id == ApprovedPayment.member_id)
        .outerjoin(OrganisationBranch, OrganisationBranch.id == MemberProfile.branch_id)
        .outerjoin(PaymentReceipt, PaymentReceipt.approved_payment_id == ApprovedPayment.id)
        .where(ApprovedPayment.organisation_id == ctx.organisation.id)
    )
    if payment_mode is not None:
        stmt = stmt.where(ApprovedPayment.payment_mode == payment_mode)
    if branch_id is not None:
        stmt = stmt.where(MemberProfile.branch_id == branch_id)
    if from_date is not None:
        stmt = stmt.where(ApprovedPayment.transaction_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(ApprovedPayment.transaction_date <= to_date)

    rows = db.execute(stmt.order_by(ApprovedPayment.approved_at.desc())).all()

    ap_ids = [ap.id for ap, _, _, _, _ in rows]
    sub_ids = [sub.id for _, sub, _, _, _ in rows]

    br_map = (
        {
            br.approved_payment_id: br
            for br in db.scalars(
                select(BankReconciliation).where(BankReconciliation.approved_payment_id.in_(ap_ids))
            )
        }
        if ap_ids
        else {}
    )

    handover_rows = (
        db.execute(
            select(CashHandoverItem.payment_submission_id, AgentCashHandover)
            .join(AgentCashHandover, AgentCashHandover.id == CashHandoverItem.cash_handover_id)
            .where(
                CashHandoverItem.payment_submission_id.in_(sub_ids),
                CashHandoverItem.is_active.is_(True),
            )
        ).all()
        if sub_ids
        else []
    )
    handover_map = {sub_id: h for sub_id, h in handover_rows}

    items: list[SettlementTrackingRowOut] = []
    total_approved = Decimal("0.00")
    total_settled = Decimal("0.00")
    unreconciled_count = 0

    for ap, sub, member, branch, receipt in rows:
        br = br_map.get(ap.id)
        ho = handover_map.get(sub.id)

        if ap.is_reversed:
            t_status = "REVERSED"
        elif br is not None:
            t_status = (
                "BANK_SETTLED"
                if br.settlement_status == SettlementStatus.SETTLED
                else "BANK_DISPUTED"
            )
        elif ap.payment_mode == PaymentMode.CASH and ho is not None:
            if ho.status == CashHandoverStatus.VERIFIED:
                t_status = "CASH_HANDOVER_VERIFIED"
            elif ho.status == CashHandoverStatus.DISCREPANCY:
                t_status = "CASH_HANDOVER_DISCREPANCY"
            else:
                t_status = "CASH_HANDOVER_PENDING"
        else:
            t_status = "UNRECONCILED"

        if tracking_status and t_status != tracking_status:
            continue

        if not ap.is_reversed:
            total_approved += Decimal(ap.amount_inr)
            if br is not None and br.settlement_status == SettlementStatus.SETTLED:
                total_settled += Decimal(br.settled_amount_inr)
        if t_status == "UNRECONCILED":
            unreconciled_count += 1

        items.append(
            SettlementTrackingRowOut(
                approved_payment_id=ap.id,
                submission_reference=sub.submission_reference,
                receipt_number=receipt.receipt_number if receipt else None,
                member_code=member.member_code,
                member_name=member.full_name,
                branch_id=member.branch_id,
                branch_name=branch.name if branch else None,
                payment_mode=ap.payment_mode,
                amount_inr=ap.amount_inr,
                transaction_date=ap.transaction_date,
                approved_at=ap.approved_at,
                is_reversed=ap.is_reversed,
                settlement_tracking_status=t_status,
                bank_reconciliation=_serialize_bank_reconciliation(br) if br else None,
                handover_reference=ho.handover_reference if ho else None,
            )
        )

    return SettlementTrackingListOut(
        items=items,
        total=len(items),
        total_approved_inr=total_approved.quantize(Decimal("0.01")),
        total_bank_settled_inr=total_settled.quantize(Decimal("0.01")),
        unreconciled_count=unreconciled_count,
    )
