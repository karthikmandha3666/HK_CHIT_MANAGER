"""Backend source-of-truth financial reporting and CSV/PDF export service (Phase 7)."""

import csv
import io
import uuid
from calendar import monthrange
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.tenancy import TenantContext
from app.models.directory import AgentProfile, MemberProfile
from app.models.enums import (
    CashHandoverStatus,
    DiscrepancyStatus,
    DueStatus,
    PaymentMode,
    ReceiptStatus,
    SubmissionStatus,
    SubscriptionStatus,
)
from app.models.ledger import (
    ApprovedPayment,
    ApprovedPaymentAllocation,
    PaymentDecision,
    PaymentReceipt,
    PaymentReversal,
)
from app.models.organisation import OrganisationBranch
from app.models.payment import PaymentSubmission
from app.models.reconciliation import (
    AgentCashHandover,
    BankReconciliation,
    CashDiscrepancy,
)
from app.models.scheme import ChitScheme, SchemeSubscription, SubscriptionDue
from app.schemas.reconciliation import (
    AgentCollectionReportOut,
    AgentCollectionRowOut,
    DailyCollectionReportOut,
    DailyCollectionRowOut,
    MemberOutstandingDueRowOut,
    MemberOutstandingDuesReportOut,
    ModeBreakdownOut,
    MonthlyCollectionReportOut,
    MonthlyDayTrendOut,
    ReceiptRegisterReportOut,
    ReceiptRegisterRowOut,
    RejectedReversedReportOut,
    RejectedReversedRowOut,
    SchemeCollectionReportOut,
    SchemeCollectionRowOut,
)
from app.services.audit_service import record_audit_event
from app.services.pdf_service import ReportPdfData, build_report_pdf_bytes


def _safe_csv_cell(value: object) -> str:
    s = "" if value is None else str(value)
    if s and s[0] in ("=", "+", "@", "\t", "\r"):
        return f"'{s}"
    if s.startswith("-") and not s[1:].replace(".", "", 1).isdigit():
        return f"'{s}"
    return s


def _resolve_branch(
    db: Session, organisation_id: uuid.UUID, branch_id: uuid.UUID | None
) -> str | None:
    if branch_id is None:
        return None
    branch = db.scalar(
        select(OrganisationBranch).where(
            OrganisationBranch.organisation_id == organisation_id,
            OrganisationBranch.id == branch_id,
        )
    )
    if branch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found.")
    return branch.name


def _mode_breakdown_from_rows(pairs: list[tuple[PaymentMode, Decimal]]) -> list[ModeBreakdownOut]:
    counts: dict[PaymentMode, int] = {}
    totals: dict[PaymentMode, Decimal] = {}
    for mode, amt in pairs:
        counts[mode] = counts.get(mode, 0) + 1
        totals[mode] = totals.get(mode, Decimal("0.00")) + Decimal(amt)
    return [
        ModeBreakdownOut(
            payment_mode=mode,
            transaction_count=counts.get(mode, 0),
            total_inr=totals.get(mode, Decimal("0.00")).quantize(Decimal("0.01")),
        )
        for mode in (PaymentMode.UPI, PaymentMode.BANK_TRANSFER, PaymentMode.CASH)
        if counts.get(mode, 0) > 0
    ]


def get_daily_collection_report(
    db: Session,
    ctx: TenantContext,
    *,
    report_date: date,
    branch_id: uuid.UUID | None = None,
) -> DailyCollectionReportOut:
    branch_name = _resolve_branch(db, ctx.organisation.id, branch_id)
    stmt = (
        select(
            ApprovedPayment,
            MemberProfile,
            OrganisationBranch,
            AgentProfile,
            PaymentReceipt,
            BankReconciliation,
        )
        .join(MemberProfile, MemberProfile.id == ApprovedPayment.member_id)
        .outerjoin(OrganisationBranch, OrganisationBranch.id == MemberProfile.branch_id)
        .outerjoin(AgentProfile, AgentProfile.id == ApprovedPayment.collected_by_agent_id)
        .outerjoin(PaymentReceipt, PaymentReceipt.approved_payment_id == ApprovedPayment.id)
        .outerjoin(BankReconciliation, BankReconciliation.approved_payment_id == ApprovedPayment.id)
        .where(
            ApprovedPayment.organisation_id == ctx.organisation.id,
            ApprovedPayment.is_reversed.is_(False),
            ApprovedPayment.transaction_date == report_date,
        )
    )
    if branch_id is not None:
        stmt = stmt.where(MemberProfile.branch_id == branch_id)

    records = db.execute(stmt.order_by(ApprovedPayment.approved_at.asc())).all()
    rows: list[DailyCollectionRowOut] = []
    pairs: list[tuple[PaymentMode, Decimal]] = []
    total = Decimal("0.00")

    for ap, member, branch, agent, receipt, br in records:
        amt = Decimal(ap.amount_inr).quantize(Decimal("0.01"))
        total += amt
        pairs.append((ap.payment_mode, amt))
        settlement_label = (
            f"BANK_{br.settlement_status.value}"
            if br is not None
            else ("CASH_COLLECTION" if ap.payment_mode == PaymentMode.CASH else "UNRECONCILED")
        )
        rows.append(
            DailyCollectionRowOut(
                approved_payment_id=ap.id,
                receipt_number=receipt.receipt_number if receipt else None,
                member_code=member.member_code,
                member_name=member.full_name,
                branch_name=branch.name if branch else None,
                agent_name=agent.full_name if agent else None,
                payment_mode=ap.payment_mode,
                amount_inr=amt,
                transaction_date=ap.transaction_date,
                settlement_status=settlement_label,
            )
        )

    return DailyCollectionReportOut(
        report_date=report_date,
        branch_id=branch_id,
        branch_name=branch_name,
        total_transactions=len(rows),
        total_collected_inr=total.quantize(Decimal("0.01")),
        mode_breakdown=_mode_breakdown_from_rows(pairs),
        rows=rows,
    )


def get_monthly_collection_report(
    db: Session,
    ctx: TenantContext,
    *,
    year: int,
    month: int,
    branch_id: uuid.UUID | None = None,
) -> MonthlyCollectionReportOut:
    branch_name = _resolve_branch(db, ctx.organisation.id, branch_id)
    start_d = date(year, month, 1)
    end_d = date(year, month, monthrange(year, month)[1])

    stmt = (
        select(ApprovedPayment)
        .join(MemberProfile, MemberProfile.id == ApprovedPayment.member_id)
        .where(
            ApprovedPayment.organisation_id == ctx.organisation.id,
            ApprovedPayment.is_reversed.is_(False),
            ApprovedPayment.transaction_date >= start_d,
            ApprovedPayment.transaction_date <= end_d,
        )
    )
    if branch_id is not None:
        stmt = stmt.where(MemberProfile.branch_id == branch_id)

    records = list(db.scalars(stmt.order_by(ApprovedPayment.transaction_date.asc())))
    day_counts: dict[date, int] = {}
    day_totals: dict[date, Decimal] = {}
    pairs: list[tuple[PaymentMode, Decimal]] = []
    grand_total = Decimal("0.00")

    for ap in records:
        amt = Decimal(ap.amount_inr).quantize(Decimal("0.01"))
        grand_total += amt
        pairs.append((ap.payment_mode, amt))
        day_counts[ap.transaction_date] = day_counts.get(ap.transaction_date, 0) + 1
        day_totals[ap.transaction_date] = day_totals.get(ap.transaction_date, Decimal("0.00")) + amt

    daily_list = [
        MonthlyDayTrendOut(
            collection_date=d,
            transaction_count=day_counts[d],
            total_inr=day_totals[d].quantize(Decimal("0.01")),
        )
        for d in sorted(day_totals.keys())
    ]

    return MonthlyCollectionReportOut(
        year=year,
        month=month,
        branch_id=branch_id,
        branch_name=branch_name,
        total_transactions=len(records),
        total_collected_inr=grand_total.quantize(Decimal("0.01")),
        mode_breakdown=_mode_breakdown_from_rows(pairs),
        daily_breakdown=daily_list,
    )


def get_member_outstanding_dues_report(
    db: Session,
    ctx: TenantContext,
    *,
    as_of_date: date,
    branch_id: uuid.UUID | None = None,
) -> MemberOutstandingDuesReportOut:
    branch_name = _resolve_branch(db, ctx.organisation.id, branch_id)

    stmt = (
        select(SubscriptionDue, MemberProfile, OrganisationBranch, AgentProfile)
        .join(MemberProfile, MemberProfile.id == SubscriptionDue.member_id)
        .outerjoin(OrganisationBranch, OrganisationBranch.id == MemberProfile.branch_id)
        .outerjoin(AgentProfile, AgentProfile.id == MemberProfile.assigned_agent_id)
        .where(
            SubscriptionDue.organisation_id == ctx.organisation.id,
            SubscriptionDue.due_date <= as_of_date,
            SubscriptionDue.status.notin_((DueStatus.WAIVED, DueStatus.CANCELLED)),
        )
    )
    if branch_id is not None:
        stmt = stmt.where(MemberProfile.branch_id == branch_id)

    due_rows = db.execute(stmt.order_by(MemberProfile.member_code.asc())).all()
    due_ids = [d.id for d, _, _, _ in due_rows]

    settled_map: dict[uuid.UUID, Decimal] = {}
    if due_ids:
        alloc_sums = db.execute(
            select(
                ApprovedPaymentAllocation.subscription_due_id,
                func.coalesce(func.sum(ApprovedPaymentAllocation.allocated_amount_inr), 0),
            )
            .where(
                ApprovedPaymentAllocation.organisation_id == ctx.organisation.id,
                ApprovedPaymentAllocation.subscription_due_id.in_(due_ids),
                ApprovedPaymentAllocation.is_reversed.is_(False),
            )
            .group_by(ApprovedPaymentAllocation.subscription_due_id)
        ).all()
        for did, amt in alloc_sums:
            settled_map[did] = Decimal(amt or 0).quantize(Decimal("0.01"))

    member_buckets: dict[uuid.UUID, dict[str, object]] = {}
    for due, member, branch, agent in due_rows:
        due_amt = Decimal(due.amount_due_inr).quantize(Decimal("0.01"))
        paid_amt = settled_map.get(due.id, Decimal("0.00"))
        remaining = max(Decimal("0.00"), (due_amt - paid_amt).quantize(Decimal("0.01")))
        if remaining <= Decimal("0.00"):
            continue
        bucket = member_buckets.setdefault(
            member.id,
            {
                "member": member,
                "branch_name": branch.name if branch else None,
                "agent_name": agent.full_name if agent else None,
                "count": 0,
                "due_sum": Decimal("0.00"),
                "paid_sum": Decimal("0.00"),
                "out_sum": Decimal("0.00"),
            },
        )
        bucket["count"] = int(bucket["count"]) + 1  # type: ignore[arg-type]
        bucket["due_sum"] = Decimal(bucket["due_sum"]) + due_amt  # type: ignore[arg-type]
        bucket["paid_sum"] = Decimal(bucket["paid_sum"]) + paid_amt  # type: ignore[arg-type]
        bucket["out_sum"] = Decimal(bucket["out_sum"]) + remaining  # type: ignore[arg-type]

    rows: list[MemberOutstandingDueRowOut] = []
    grand_out = Decimal("0.00")
    for bucket in member_buckets.values():
        member = bucket["member"]
        assert isinstance(member, MemberProfile)
        out_amt = Decimal(bucket["out_sum"]).quantize(Decimal("0.01"))  # type: ignore[arg-type]
        grand_out += out_amt
        rows.append(
            MemberOutstandingDueRowOut(
                member_id=member.id,
                member_code=member.member_code,
                member_name=member.full_name,
                mobile_number=member.mobile_number,
                branch_name=bucket["branch_name"],  # type: ignore[arg-type]
                assigned_agent_name=bucket["agent_name"],  # type: ignore[arg-type]
                unpaid_dues_count=int(bucket["count"]),  # type: ignore[arg-type]
                total_due_inr=Decimal(bucket["due_sum"]).quantize(Decimal("0.01")),  # type: ignore[arg-type]
                total_approved_paid_inr=Decimal(bucket["paid_sum"]).quantize(Decimal("0.01")),  # type: ignore[arg-type]
                outstanding_inr=out_amt,
            )
        )

    rows.sort(key=lambda r: Decimal(r.outstanding_inr), reverse=True)
    return MemberOutstandingDuesReportOut(
        as_of_date=as_of_date,
        branch_id=branch_id,
        branch_name=branch_name,
        total_members_with_dues=len(rows),
        total_outstanding_inr=grand_out.quantize(Decimal("0.01")),
        rows=rows,
    )


def get_scheme_collection_report(
    db: Session,
    ctx: TenantContext,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
) -> SchemeCollectionReportOut:
    branch_name = _resolve_branch(db, ctx.organisation.id, branch_id)
    scheme_stmt = (
        select(ChitScheme, OrganisationBranch)
        .outerjoin(OrganisationBranch, OrganisationBranch.id == ChitScheme.branch_id)
        .where(ChitScheme.organisation_id == ctx.organisation.id)
    )
    if branch_id is not None:
        scheme_stmt = scheme_stmt.where(ChitScheme.branch_id == branch_id)
    schemes = db.execute(scheme_stmt.order_by(ChitScheme.scheme_code.asc())).all()

    rows: list[SchemeCollectionRowOut] = []
    grand_total = Decimal("0.00")

    for scheme, branch in schemes:
        sub_count = (
            db.scalar(
                select(func.count(SchemeSubscription.id)).where(
                    SchemeSubscription.organisation_id == ctx.organisation.id,
                    SchemeSubscription.scheme_id == scheme.id,
                    SchemeSubscription.status == SubscriptionStatus.ACTIVE,
                )
            )
            or 0
        )
        alloc_stmt = (
            select(ApprovedPaymentAllocation, ApprovedPayment)
            .join(
                ApprovedPayment,
                ApprovedPayment.id == ApprovedPaymentAllocation.approved_payment_id,
            )
            .where(
                ApprovedPaymentAllocation.organisation_id == ctx.organisation.id,
                ApprovedPaymentAllocation.scheme_id == scheme.id,
            )
        )
        if from_date is not None:
            alloc_stmt = alloc_stmt.where(ApprovedPayment.transaction_date >= from_date)
        if to_date is not None:
            alloc_stmt = alloc_stmt.where(ApprovedPayment.transaction_date <= to_date)

        allocs = db.execute(alloc_stmt).all()
        collected = Decimal("0.00")
        reversed_amt = Decimal("0.00")
        active_tx_ids: set[uuid.UUID] = set()
        for alloc, ap in allocs:
            amt = Decimal(alloc.allocated_amount_inr).quantize(Decimal("0.01"))
            if alloc.is_reversed or ap.is_reversed:
                reversed_amt += amt
            else:
                collected += amt
                active_tx_ids.add(ap.id)

        grand_total += collected
        rows.append(
            SchemeCollectionRowOut(
                scheme_id=scheme.id,
                scheme_code=scheme.scheme_code,
                scheme_name=scheme.name,
                branch_name=branch.name if branch else None,
                active_subscriptions=sub_count,
                approved_transactions=len(active_tx_ids),
                collected_inr=collected.quantize(Decimal("0.01")),
                reversed_inr=reversed_amt.quantize(Decimal("0.01")),
            )
        )

    return SchemeCollectionReportOut(
        from_date=from_date,
        to_date=to_date,
        branch_id=branch_id,
        branch_name=branch_name,
        total_collected_inr=grand_total.quantize(Decimal("0.01")),
        rows=rows,
    )


def get_agent_collection_report(
    db: Session,
    ctx: TenantContext,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
) -> AgentCollectionReportOut:
    branch_name = _resolve_branch(db, ctx.organisation.id, branch_id)
    agent_stmt = (
        select(AgentProfile, OrganisationBranch)
        .outerjoin(OrganisationBranch, OrganisationBranch.id == AgentProfile.branch_id)
        .where(AgentProfile.organisation_id == ctx.organisation.id)
    )
    if branch_id is not None:
        agent_stmt = agent_stmt.where(AgentProfile.branch_id == branch_id)
    agents = db.execute(agent_stmt.order_by(AgentProfile.agent_code.asc())).all()

    rows: list[AgentCollectionRowOut] = []
    grand_total = Decimal("0.00")

    for agent, branch in agents:
        ap_stmt = select(ApprovedPayment).where(
            ApprovedPayment.organisation_id == ctx.organisation.id,
            ApprovedPayment.collected_by_agent_id == agent.id,
            ApprovedPayment.is_reversed.is_(False),
        )
        if from_date is not None:
            ap_stmt = ap_stmt.where(ApprovedPayment.transaction_date >= from_date)
        if to_date is not None:
            ap_stmt = ap_stmt.where(ApprovedPayment.transaction_date <= to_date)
        approved_list = list(db.scalars(ap_stmt))
        approved_amt = sum(
            (Decimal(a.amount_inr) for a in approved_list), Decimal("0.00")
        ).quantize(Decimal("0.01"))

        sub_stmt = select(func.coalesce(func.sum(PaymentSubmission.amount_inr), 0)).where(
            PaymentSubmission.organisation_id == ctx.organisation.id,
            PaymentSubmission.collected_by_agent_id == agent.id,
            PaymentSubmission.payment_mode == PaymentMode.CASH,
            PaymentSubmission.status.in_(
                (SubmissionStatus.SUBMITTED, SubmissionStatus.UNDER_VERIFICATION)
            ),
        )
        if from_date is not None:
            sub_stmt = sub_stmt.where(PaymentSubmission.transaction_date >= from_date)
        if to_date is not None:
            sub_stmt = sub_stmt.where(PaymentSubmission.transaction_date <= to_date)
        pending_cash = Decimal(db.scalar(sub_stmt) or 0).quantize(Decimal("0.01"))

        ho_stmt = select(AgentCashHandover).where(
            AgentCashHandover.organisation_id == ctx.organisation.id,
            AgentCashHandover.agent_id == agent.id,
            AgentCashHandover.status.in_(
                (CashHandoverStatus.VERIFIED, CashHandoverStatus.DISCREPANCY)
            ),
        )
        if from_date is not None:
            ho_stmt = ho_stmt.where(AgentCashHandover.handover_date >= from_date)
        if to_date is not None:
            ho_stmt = ho_stmt.where(AgentCashHandover.handover_date <= to_date)
        verified_handover = sum(
            (Decimal(h.verified_total_inr or h.expected_total_inr) for h in db.scalars(ho_stmt)),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"))

        open_disc = (
            db.scalar(
                select(func.count(CashDiscrepancy.id)).where(
                    CashDiscrepancy.organisation_id == ctx.organisation.id,
                    CashDiscrepancy.agent_id == agent.id,
                    CashDiscrepancy.status == DiscrepancyStatus.OPEN,
                )
            )
            or 0
        )

        grand_total += approved_amt
        rows.append(
            AgentCollectionRowOut(
                agent_id=agent.id,
                agent_code=agent.agent_code,
                agent_name=agent.full_name,
                branch_name=branch.name if branch else None,
                approved_collections_count=len(approved_list),
                approved_collected_inr=approved_amt,
                pending_cash_slips_inr=pending_cash,
                verified_handover_inr=verified_handover,
                open_discrepancy_count=open_disc,
            )
        )

    return AgentCollectionReportOut(
        from_date=from_date,
        to_date=to_date,
        branch_id=branch_id,
        branch_name=branch_name,
        total_approved_inr=grand_total.quantize(Decimal("0.01")),
        rows=rows,
    )


def get_rejected_reversed_report(
    db: Session,
    ctx: TenantContext,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
) -> RejectedReversedReportOut:
    branch_name = _resolve_branch(db, ctx.organisation.id, branch_id)

    rej_stmt = (
        select(PaymentSubmission, MemberProfile, OrganisationBranch, PaymentDecision)
        .join(MemberProfile, MemberProfile.id == PaymentSubmission.member_id)
        .outerjoin(OrganisationBranch, OrganisationBranch.id == MemberProfile.branch_id)
        .outerjoin(
            PaymentDecision,
            (PaymentDecision.payment_submission_id == PaymentSubmission.id)
            & (PaymentDecision.decision == "REJECT"),
        )
        .where(
            PaymentSubmission.organisation_id == ctx.organisation.id,
            PaymentSubmission.status == SubmissionStatus.REJECTED,
        )
    )
    if branch_id is not None:
        rej_stmt = rej_stmt.where(MemberProfile.branch_id == branch_id)
    if from_date is not None:
        rej_stmt = rej_stmt.where(PaymentSubmission.transaction_date >= from_date)
    if to_date is not None:
        rej_stmt = rej_stmt.where(PaymentSubmission.transaction_date <= to_date)

    rev_stmt = (
        select(PaymentReversal, ApprovedPayment, MemberProfile, OrganisationBranch)
        .join(ApprovedPayment, ApprovedPayment.id == PaymentReversal.approved_payment_id)
        .join(MemberProfile, MemberProfile.id == ApprovedPayment.member_id)
        .outerjoin(OrganisationBranch, OrganisationBranch.id == MemberProfile.branch_id)
        .where(PaymentReversal.organisation_id == ctx.organisation.id)
    )
    if branch_id is not None:
        rev_stmt = rev_stmt.where(MemberProfile.branch_id == branch_id)
    if from_date is not None:
        rev_stmt = rev_stmt.where(ApprovedPayment.transaction_date >= from_date)
    if to_date is not None:
        rev_stmt = rev_stmt.where(ApprovedPayment.transaction_date <= to_date)

    rows: list[RejectedReversedRowOut] = []
    rej_count = 0
    rej_total = Decimal("0.00")
    for sub, member, branch, dec in db.execute(rej_stmt).all():
        amt = Decimal(sub.amount_inr).quantize(Decimal("0.01"))
        rej_count += 1
        rej_total += amt
        rows.append(
            RejectedReversedRowOut(
                event_kind="REJECTED_SUBMISSION",
                reference_number=sub.submission_reference,
                member_code=member.member_code,
                member_name=member.full_name,
                branch_name=branch.name if branch else None,
                payment_mode=sub.payment_mode,
                amount_inr=amt,
                event_date=dec.decided_at.date() if dec else sub.transaction_date,
                reason=sub.rejection_reason or (dec.reason if dec else None),
            )
        )

    rev_count = 0
    rev_total = Decimal("0.00")
    for rev, ap, member, branch in db.execute(rev_stmt).all():
        amt = Decimal(rev.reversal_amount_inr).quantize(Decimal("0.01"))
        rev_count += 1
        rev_total += amt
        rows.append(
            RejectedReversedRowOut(
                event_kind="REVERSED_PAYMENT",
                reference_number=rev.reversal_reference,
                member_code=member.member_code,
                member_name=member.full_name,
                branch_name=branch.name if branch else None,
                payment_mode=ap.payment_mode,
                amount_inr=amt,
                event_date=rev.reversed_at.date(),
                reason=rev.reason,
            )
        )

    rows.sort(key=lambda r: r.event_date, reverse=True)
    return RejectedReversedReportOut(
        from_date=from_date,
        to_date=to_date,
        branch_id=branch_id,
        branch_name=branch_name,
        rejected_count=rej_count,
        rejected_total_inr=rej_total.quantize(Decimal("0.01")),
        reversed_count=rev_count,
        reversed_total_inr=rev_total.quantize(Decimal("0.01")),
        rows=rows,
    )


def get_receipt_register_report(
    db: Session,
    ctx: TenantContext,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
) -> ReceiptRegisterReportOut:
    branch_name = _resolve_branch(db, ctx.organisation.id, branch_id)
    stmt = (
        select(PaymentReceipt, ApprovedPayment, MemberProfile, OrganisationBranch)
        .join(ApprovedPayment, ApprovedPayment.id == PaymentReceipt.approved_payment_id)
        .join(MemberProfile, MemberProfile.id == PaymentReceipt.member_id)
        .outerjoin(OrganisationBranch, OrganisationBranch.id == MemberProfile.branch_id)
        .where(PaymentReceipt.organisation_id == ctx.organisation.id)
    )
    if branch_id is not None:
        stmt = stmt.where(MemberProfile.branch_id == branch_id)
    if from_date is not None:
        stmt = stmt.where(ApprovedPayment.transaction_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(ApprovedPayment.transaction_date <= to_date)

    records = db.execute(stmt.order_by(PaymentReceipt.receipt_number.asc())).all()
    rows: list[ReceiptRegisterRowOut] = []
    issued_count = 0
    issued_total = Decimal("0.00")
    cancelled_count = 0

    for receipt, ap, member, branch in records:
        amt = Decimal(receipt.amount_inr).quantize(Decimal("0.01"))
        if receipt.status == ReceiptStatus.ISSUED:
            issued_count += 1
            issued_total += amt
        else:
            cancelled_count += 1
        rows.append(
            ReceiptRegisterRowOut(
                receipt_id=receipt.id,
                receipt_number=receipt.receipt_number,
                verification_code=receipt.verification_code,
                member_code=member.member_code,
                member_name=member.full_name,
                branch_name=branch.name if branch else None,
                payment_mode=ap.payment_mode,
                amount_inr=amt,
                issued_date=ap.transaction_date,
                status=receipt.status,
                cancellation_reason=receipt.cancellation_reason,
            )
        )

    return ReceiptRegisterReportOut(
        from_date=from_date,
        to_date=to_date,
        branch_id=branch_id,
        branch_name=branch_name,
        total_issued_count=issued_count,
        total_issued_inr=issued_total.quantize(Decimal("0.01")),
        total_cancelled_count=cancelled_count,
        rows=rows,
    )


ReportKind = Literal[
    "daily_collections",
    "monthly_collections",
    "outstanding_dues",
    "scheme_collections",
    "agent_collections",
    "rejected_reversed",
    "receipt_register",
]


def export_report_file(
    db: Session,
    ctx: TenantContext,
    *,
    report_type: ReportKind,
    fmt: Literal["csv", "pdf"],
    report_date: date | None = None,
    year: int | None = None,
    month: int | None = None,
    as_of_date: date | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
    ip_address: str | None = None,
) -> tuple[bytes, str, str]:
    """Build CSV or PDF export bytes for any supported Phase 7 report and log audit event."""
    today = date.today()
    title = ""
    filter_summary = ""
    kpis: list[tuple[str, str]] = []
    headers: list[str] = []
    table_rows: list[list[str]] = []

    if report_type == "daily_collections":
        r = get_daily_collection_report(
            db, ctx, report_date=report_date or today, branch_id=branch_id
        )
        title = "Daily Collection Report"
        filter_summary = f"Date: {r.report_date} | Branch: {r.branch_name or 'All Branches'}"
        kpis = [
            ("Transactions", str(r.total_transactions)),
            ("Total", f"INR {r.total_collected_inr:,.2f}"),
        ]
        headers = [
            "Receipt No.",
            "Member Code",
            "Member",
            "Branch",
            "Mode",
            "Amount (INR)",
            "Settlement",
        ]
        table_rows = [
            [
                row.receipt_number or "-",
                row.member_code,
                row.member_name,
                row.branch_name or "Main",
                row.payment_mode.value,
                f"{row.amount_inr:.2f}",
                row.settlement_status,
            ]
            for row in r.rows
        ]
    elif report_type == "monthly_collections":
        y = year or today.year
        m = month or today.month
        r = get_monthly_collection_report(db, ctx, year=y, month=m, branch_id=branch_id)
        title = f"Monthly Collection Report ({y}-{m:02d})"
        filter_summary = f"Month: {y}-{m:02d} | Branch: {r.branch_name or 'All Branches'}"
        kpis = [
            ("Transactions", str(r.total_transactions)),
            ("Total", f"INR {r.total_collected_inr:,.2f}"),
        ]
        headers = ["Date", "Transactions", "Collected (INR)"]
        table_rows = [
            [row.collection_date.isoformat(), str(row.transaction_count), f"{row.total_inr:.2f}"]
            for row in r.daily_breakdown
        ]
    elif report_type == "outstanding_dues":
        r = get_member_outstanding_dues_report(
            db, ctx, as_of_date=as_of_date or today, branch_id=branch_id
        )
        title = "Member Outstanding Dues Report"
        filter_summary = f"As of: {r.as_of_date} | Branch: {r.branch_name or 'All Branches'}"
        kpis = [
            ("Members With Dues", str(r.total_members_with_dues)),
            ("Outstanding", f"INR {r.total_outstanding_inr:,.2f}"),
        ]
        headers = ["Member Code", "Member", "Mobile", "Branch", "Unpaid Count", "Outstanding (INR)"]
        table_rows = [
            [
                row.member_code,
                row.member_name,
                row.mobile_number,
                row.branch_name or "Main",
                str(row.unpaid_dues_count),
                f"{row.outstanding_inr:.2f}",
            ]
            for row in r.rows
        ]
    elif report_type == "scheme_collections":
        r = get_scheme_collection_report(
            db, ctx, from_date=from_date, to_date=to_date, branch_id=branch_id
        )
        title = "Scheme-Wise Collection Report"
        filter_summary = (
            f"Range: {from_date or 'Start'} to {to_date or 'All'} | "
            f"Branch: {r.branch_name or 'All Branches'}"
        )
        kpis = [("Total Collected", f"INR {r.total_collected_inr:,.2f}")]
        headers = [
            "Scheme Code",
            "Scheme Name",
            "Branch",
            "Active Tickets",
            "Collected (INR)",
            "Reversed (INR)",
        ]
        table_rows = [
            [
                row.scheme_code,
                row.scheme_name,
                row.branch_name or "All",
                str(row.active_subscriptions),
                f"{row.collected_inr:.2f}",
                f"{row.reversed_inr:.2f}",
            ]
            for row in r.rows
        ]
    elif report_type == "agent_collections":
        r = get_agent_collection_report(
            db, ctx, from_date=from_date, to_date=to_date, branch_id=branch_id
        )
        title = "Agent-Wise Collection & Handover Report"
        filter_summary = (
            f"Range: {from_date or 'Start'} to {to_date or 'All'} | "
            f"Branch: {r.branch_name or 'All Branches'}"
        )
        kpis = [("Approved Total", f"INR {r.total_approved_inr:,.2f}")]
        headers = [
            "Agent Code",
            "Agent Name",
            "Approved (INR)",
            "Pending Cash (INR)",
            "Verified Handover (INR)",
            "Open Disc.",
        ]
        table_rows = [
            [
                row.agent_code,
                row.agent_name,
                f"{row.approved_collected_inr:.2f}",
                f"{row.pending_cash_slips_inr:.2f}",
                f"{row.verified_handover_inr:.2f}",
                str(row.open_discrepancy_count),
            ]
            for row in r.rows
        ]
    elif report_type == "rejected_reversed":
        r = get_rejected_reversed_report(
            db, ctx, from_date=from_date, to_date=to_date, branch_id=branch_id
        )
        title = "Rejected & Reversed Payments Report"
        filter_summary = (
            f"Range: {from_date or 'Start'} to {to_date or 'All'} | "
            f"Branch: {r.branch_name or 'All Branches'}"
        )
        kpis = [
            ("Rejected", f"{r.rejected_count} (INR {r.rejected_total_inr:,.2f})"),
            ("Reversed", f"{r.reversed_count} (INR {r.reversed_total_inr:,.2f})"),
        ]
        headers = ["Kind", "Reference", "Member", "Mode", "Amount (INR)", "Date", "Reason"]
        table_rows = [
            [
                row.event_kind,
                row.reference_number,
                f"{row.member_code} {row.member_name}",
                row.payment_mode.value,
                f"{row.amount_inr:.2f}",
                row.event_date.isoformat(),
                row.reason or "-",
            ]
            for row in r.rows
        ]
    else:
        r = get_receipt_register_report(
            db, ctx, from_date=from_date, to_date=to_date, branch_id=branch_id
        )
        title = "Official Receipt Register"
        filter_summary = (
            f"Range: {from_date or 'Start'} to {to_date or 'All'} | "
            f"Branch: {r.branch_name or 'All Branches'}"
        )
        kpis = [
            ("Issued Receipts", f"{r.total_issued_count} (INR {r.total_issued_inr:,.2f})"),
            ("Cancelled", str(r.total_cancelled_count)),
        ]
        headers = ["Receipt No.", "Member Code", "Member", "Mode", "Amount (INR)", "Date", "Status"]
        table_rows = [
            [
                row.receipt_number,
                row.member_code,
                row.member_name,
                row.payment_mode.value,
                f"{row.amount_inr:.2f}",
                row.issued_date.isoformat(),
                row.status.value,
            ]
            for row in r.rows
        ]

    record_audit_event(
        db,
        event_type="REPORT_EXPORTED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="financial_report",
        resource_id=report_type,
        details={"format": fmt, "rows_count": len(table_rows), "filter_summary": filter_summary},
        ip_address=ip_address,
    )
    db.commit()

    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow([_safe_csv_cell(h) for h in headers])
        for row in table_rows:
            writer.writerow([_safe_csv_cell(c) for c in row])
        return buf.getvalue().encode("utf-8"), f"{report_type}.csv", "text/csv; charset=utf-8"

    pdf_bytes = build_report_pdf_bytes(
        ReportPdfData(
            company_name=ctx.organisation.name,
            report_title=title,
            filter_summary=filter_summary,
            kpis=kpis,
            headers=headers,
            rows=table_rows,
        )
    )
    return pdf_bytes, f"{report_type}.pdf", "application/pdf"
