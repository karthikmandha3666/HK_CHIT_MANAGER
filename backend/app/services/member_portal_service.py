"""Service layer for Phase 6 Member Self-Service Portal."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.tenancy import TenantContext
from app.models.directory import MemberProfile
from app.models.enums import (
    DueStatus,
    ReceiptStatus,
    SubmissionStatus,
    SubscriptionStatus,
)
from app.models.ledger import (
    ApprovedPayment,
    MemberNotification,
    PaymentReceipt,
)
from app.models.organisation import CompanyProfile
from app.models.payment import PaymentSubmission
from app.models.scheme import SchemeSubscription
from app.schemas.directory import AgentSummaryOut, MemberSelfProfileOut
from app.schemas.ledger import (
    ApprovedPaymentListOut,
    MemberNotificationListOut,
    MemberNotificationOut,
    PaymentReceiptListOut,
)
from app.schemas.member_portal import (
    MemberDashboardOut,
    MemberSelfUpdateIn,
    MemberSupportOut,
)
from app.services.audit_service import record_audit_event
from app.services.directory_service import _resolve_active_member_for_user, _to_member_out
from app.services.ledger_service import _serialize_approved_payment, _serialize_receipt
from app.services.payment_service import _list_submittable_dues, _serialize_submission

PLATFORM_TECH_DISCLAIMER = (
    "HK Chit Manager provides software technology only. It does not operate chit funds, "
    "collect or hold chit money, act as a foreman or agent, or guarantee payouts."
)


def _agent_summary(member: MemberProfile) -> AgentSummaryOut | None:
    if member.assigned_agent is None:
        return None
    return AgentSummaryOut.model_validate(member.assigned_agent)


def _serialize_notification(n: MemberNotification) -> MemberNotificationOut:
    return MemberNotificationOut(
        id=n.id,
        organisation_id=n.organisation_id,
        member_id=n.member_id,
        category=n.category,
        title=n.title,
        body=n.body,
        related_resource_type=n.related_resource_type,
        related_resource_id=n.related_resource_id,
        is_read=n.is_read,
        read_at=n.read_at,
        created_at=n.created_at,
    )


def get_member_dashboard(db: Session, ctx: TenantContext) -> MemberDashboardOut:
    """Build member-scoped summary KPIs, next due, unread count, recent receipts & submissions."""
    member = _resolve_active_member_for_user(db, ctx=ctx)

    approved_total = db.scalar(
        select(func.coalesce(func.sum(ApprovedPayment.amount_inr), 0)).where(
            ApprovedPayment.organisation_id == ctx.organisation.id,
            ApprovedPayment.member_id == member.id,
            ApprovedPayment.is_reversed.is_(False),
        )
    )
    pending_total = db.scalar(
        select(func.coalesce(func.sum(PaymentSubmission.amount_inr), 0)).where(
            PaymentSubmission.organisation_id == ctx.organisation.id,
            PaymentSubmission.member_id == member.id,
            PaymentSubmission.status.in_(
                (SubmissionStatus.SUBMITTED, SubmissionStatus.UNDER_VERIFICATION)
            ),
        )
    )

    dues = _list_submittable_dues(db, ctx.organisation.id, member.id)
    outstanding_balance = Decimal("0.00")
    upcoming_due = None
    for d in dues:
        unpaid = max(
            Decimal("0.00"),
            (Decimal(d.amount_due_inr) - Decimal(d.approved_paid_inr)).quantize(Decimal("0.01")),
        )
        outstanding_balance += unpaid
        if upcoming_due is None and d.due_status != DueStatus.APPROVED and unpaid > Decimal("0.00"):
            upcoming_due = d

    active_schemes_count = (
        db.scalar(
            select(func.count(SchemeSubscription.id)).where(
                SchemeSubscription.organisation_id == ctx.organisation.id,
                SchemeSubscription.member_id == member.id,
                SchemeSubscription.status == SubscriptionStatus.ACTIVE,
            )
        )
        or 0
    )

    unread_count = (
        db.scalar(
            select(func.count(MemberNotification.id)).where(
                MemberNotification.organisation_id == ctx.organisation.id,
                MemberNotification.member_id == member.id,
                MemberNotification.is_read.is_(False),
            )
        )
        or 0
    )

    recent_receipts_rows = list(
        db.scalars(
            select(PaymentReceipt)
            .where(
                PaymentReceipt.organisation_id == ctx.organisation.id,
                PaymentReceipt.member_id == member.id,
            )
            .order_by(PaymentReceipt.issued_at.desc())
            .limit(3)
        )
    )
    recent_subs_rows = list(
        db.scalars(
            select(PaymentSubmission)
            .where(
                PaymentSubmission.organisation_id == ctx.organisation.id,
                PaymentSubmission.member_id == member.id,
            )
            .order_by(PaymentSubmission.created_at.desc())
            .limit(3)
        )
    )

    return MemberDashboardOut(
        organisation_id=ctx.organisation.id,
        organisation_name=ctx.organisation.name,
        member_id=member.id,
        member_code=member.member_code,
        full_name=member.full_name,
        mobile_number=member.mobile_number,
        assigned_agent=_agent_summary(member),
        total_approved_paid_inr=Decimal(approved_total or 0).quantize(Decimal("0.01")),
        total_pending_submitted_inr=Decimal(pending_total or 0).quantize(Decimal("0.01")),
        total_outstanding_balance_inr=outstanding_balance.quantize(Decimal("0.01")),
        active_schemes_count=active_schemes_count,
        unread_notifications_count=unread_count,
        upcoming_due=upcoming_due,
        recent_receipts=[
            _serialize_receipt(db, r, pdf_prefix="/api/v1/member/receipts")
            for r in recent_receipts_rows
        ],
        recent_submissions=[
            _serialize_submission(db, s, download_prefix="/api/v1/payments/proofs")
            for s in recent_subs_rows
        ],
    )


def update_member_self_profile(
    db: Session,
    ctx: TenantContext,
    payload: MemberSelfUpdateIn,
) -> MemberSelfProfileOut:
    """Allow an active member to update only safe contact/nominee fields on their own profile."""
    member = _resolve_active_member_for_user(db, ctx=ctx)
    fields = payload.model_dump(exclude_unset=True)
    changed: list[str] = []
    for key, val in fields.items():
        cleaned = val.strip() if isinstance(val, str) else val
        if cleaned == "":
            cleaned = None
        if getattr(member, key) != cleaned:
            setattr(member, key, cleaned)
            changed.append(key)

    if changed:
        record_audit_event(
            db,
            event_type="MEMBER_SELF_PROFILE_UPDATED",
            organisation_id=ctx.organisation.id,
            actor_user_id=ctx.user.id,
            actor_role=ctx.membership.role.value,
            resource_type="member_profile",
            resource_id=str(member.id),
            details={"updated_fields": changed},
            ip_address=ctx.ip_address,
        )

    db.flush()
    out = MemberSelfProfileOut(
        organisation_id=ctx.organisation.id,
        organisation_name=ctx.organisation.name,
        profile=_to_member_out(db, member),
    )
    db.commit()
    return out


def list_member_own_approved_payments(
    db: Session,
    ctx: TenantContext,
    *,
    page: int = 1,
    page_size: int = 20,
) -> ApprovedPaymentListOut:
    """List verified approved payments strictly owned by the authenticated member."""
    member = _resolve_active_member_for_user(db, ctx=ctx)
    stmt = select(ApprovedPayment).where(
        ApprovedPayment.organisation_id == ctx.organisation.id,
        ApprovedPayment.member_id == member.id,
    )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    active_sum = db.scalar(
        select(func.coalesce(func.sum(ApprovedPayment.amount_inr), 0)).where(
            ApprovedPayment.organisation_id == ctx.organisation.id,
            ApprovedPayment.member_id == member.id,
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
        items=[
            _serialize_approved_payment(db, ap, pdf_prefix="/api/v1/member/receipts") for ap in rows
        ],
        total=total,
        total_active_inr=Decimal(active_sum or 0).quantize(Decimal("0.01")),
        page=page,
        page_size=page_size,
    )


def list_member_own_receipts(
    db: Session,
    ctx: TenantContext,
    *,
    page: int = 1,
    page_size: int = 20,
) -> PaymentReceiptListOut:
    """List official receipts strictly owned by the authenticated member."""
    member = _resolve_active_member_for_user(db, ctx=ctx)
    stmt = select(PaymentReceipt).where(
        PaymentReceipt.organisation_id == ctx.organisation.id,
        PaymentReceipt.member_id == member.id,
    )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    issued_sum = db.scalar(
        select(func.coalesce(func.sum(PaymentReceipt.amount_inr), 0)).where(
            PaymentReceipt.organisation_id == ctx.organisation.id,
            PaymentReceipt.member_id == member.id,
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
        items=[_serialize_receipt(db, r, pdf_prefix="/api/v1/member/receipts") for r in rows],
        total=total,
        total_issued_inr=Decimal(issued_sum or 0).quantize(Decimal("0.01")),
        page=page,
        page_size=page_size,
    )


def list_member_notifications(
    db: Session,
    ctx: TenantContext,
    *,
    unread_only: bool = False,
) -> MemberNotificationListOut:
    """Return member-owned notifications ordered newest-first plus unread counter."""
    member = _resolve_active_member_for_user(db, ctx=ctx)
    stmt = select(MemberNotification).where(
        MemberNotification.organisation_id == ctx.organisation.id,
        MemberNotification.member_id == member.id,
    )
    if unread_only:
        stmt = stmt.where(MemberNotification.is_read.is_(False))

    items = list(db.scalars(stmt.order_by(MemberNotification.created_at.desc()).limit(100)))
    total = (
        db.scalar(
            select(func.count(MemberNotification.id)).where(
                MemberNotification.organisation_id == ctx.organisation.id,
                MemberNotification.member_id == member.id,
            )
        )
        or 0
    )
    unread_count = (
        db.scalar(
            select(func.count(MemberNotification.id)).where(
                MemberNotification.organisation_id == ctx.organisation.id,
                MemberNotification.member_id == member.id,
                MemberNotification.is_read.is_(False),
            )
        )
        or 0
    )
    return MemberNotificationListOut(
        items=[_serialize_notification(n) for n in items],
        total=total,
        unread_count=unread_count,
    )


def mark_member_notification_read(
    db: Session,
    ctx: TenantContext,
    notification_id: uuid.UUID,
) -> MemberNotificationOut:
    """Mark one member notification as read after strict ownership check."""
    member = _resolve_active_member_for_user(db, ctx=ctx)
    notif = db.scalar(
        select(MemberNotification).where(
            MemberNotification.organisation_id == ctx.organisation.id,
            MemberNotification.id == notification_id,
        )
    )
    if notif is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    if notif.member_id != member.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Members may update only their own notifications.",
        )

    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(UTC)
        db.flush()

    out = _serialize_notification(notif)
    db.commit()
    return out


def mark_all_member_notifications_read(
    db: Session,
    ctx: TenantContext,
) -> MemberNotificationListOut:
    """Mark all unread notifications for the authenticated member as read."""
    member = _resolve_active_member_for_user(db, ctx=ctx)
    unread = list(
        db.scalars(
            select(MemberNotification).where(
                MemberNotification.organisation_id == ctx.organisation.id,
                MemberNotification.member_id == member.id,
                MemberNotification.is_read.is_(False),
            )
        )
    )
    now = datetime.now(UTC)
    for notif in unread:
        notif.is_read = True
        notif.read_at = now
    db.flush()
    out = list_member_notifications(db, ctx, unread_only=False)
    db.commit()
    return out


def get_member_support_info(db: Session, ctx: TenantContext) -> MemberSupportOut:
    """Return active chit fund company support contacts and regulatory disclaimer."""
    member = _resolve_active_member_for_user(db, ctx=ctx)
    profile = db.scalar(
        select(CompanyProfile).where(CompanyProfile.organisation_id == ctx.organisation.id)
    )
    return MemberSupportOut(
        organisation_id=ctx.organisation.id,
        organisation_name=ctx.organisation.name,
        legal_name=profile.legal_name if profile else ctx.organisation.name,
        registration_number=profile.registration_number if profile else None,
        contact_phone=profile.contact_phone if profile else None,
        contact_email=profile.contact_email if profile else None,
        address_line1=profile.address_line1 if profile else None,
        address_line2=profile.address_line2 if profile else None,
        city=profile.city if profile else None,
        state=profile.state if profile else None,
        pincode=profile.pincode if profile else None,
        assigned_agent=_agent_summary(member),
        platform_disclaimer=PLATFORM_TECH_DISCLAIMER,
    )
