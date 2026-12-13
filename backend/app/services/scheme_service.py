"""Service layer for Phase 3 chit scheme configuration, versioning, enrolment, and dues."""

import calendar
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.tenancy import TenantContext
from app.models.directory import AgentProfile, MemberProfile
from app.models.enums import (
    DueStatus,
    InstalmentStatus,
    MemberStatus,
    SchemeStatus,
    SubscriptionStatus,
)
from app.models.organisation import OrganisationBranch
from app.models.scheme import (
    ChitScheme,
    ChitSchemeVersion,
    SchemeInstalment,
    SchemeSubscription,
    SubscriptionDue,
)
from app.schemas.scheme import (
    ChitSchemeDetailOut,
    ChitSchemeListOut,
    ChitSchemeSummaryOut,
    ChitSchemeVersionOut,
    DuesGenerationOut,
    MemberSchemeCardOut,
    MemberSchemeDetailOut,
    SchemeAmendmentIn,
    SchemeCloseIn,
    SchemeCreateIn,
    SchemeDraftUpdateIn,
    SchemeEnrolIn,
    SchemeInstalmentOut,
    SchemeSubscriptionOut,
    SchemeTermsMixin,
    SubscriptionDueOut,
)
from app.services.audit_service import record_audit_event


def _add_months_clamped(base_year: int, base_month: int, offset: int, day_of_month: int) -> date:
    """Compute a valid calendar date offset months ahead, clamping day 29..31 to month-end."""
    total_months = (base_year * 12 + (base_month - 1)) + offset
    year = total_months // 12
    month = (total_months % 12) + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day_of_month, last_day))


def _first_cycle_offset(start_date: date, due_day_of_month: int) -> int:
    """Determine month offset (0 or 1) so the first cycle due date is never before start_date."""
    candidate = _add_months_clamped(start_date.year, start_date.month, 0, due_day_of_month)
    return 1 if candidate < start_date else 0


def _compute_due_date_for_cycle(
    start_date: date, due_day_of_month: int, instalment_number: int
) -> date:
    """Compute the deterministic due date for 1-indexed instalment_number."""
    base_offset = _first_cycle_offset(start_date, due_day_of_month)
    return _add_months_clamped(
        start_date.year,
        start_date.month,
        base_offset + (instalment_number - 1),
        due_day_of_month,
    )


def _validate_branch_in_org(
    db: Session, organisation_id: uuid.UUID, branch_id: uuid.UUID | None
) -> None:
    if branch_id is None:
        return
    branch = db.scalar(
        select(OrganisationBranch).where(
            OrganisationBranch.id == branch_id,
            OrganisationBranch.organisation_id == organisation_id,
        )
    )
    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected branch does not belong to this organisation.",
        )


def _get_scheme_or_404(
    db: Session, organisation_id: uuid.UUID, scheme_id: uuid.UUID, *, for_update: bool = False
) -> ChitScheme:
    stmt = select(ChitScheme).where(
        ChitScheme.id == scheme_id,
        ChitScheme.organisation_id == organisation_id,
    )
    if for_update:
        stmt = stmt.with_for_update()
    scheme = db.scalar(stmt)
    if scheme is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chit scheme not found.")
    return scheme


def _get_current_version(db: Session, scheme: ChitScheme) -> ChitSchemeVersion:
    version = db.scalar(
        select(ChitSchemeVersion).where(
            ChitSchemeVersion.scheme_id == scheme.id,
            ChitSchemeVersion.version_number == scheme.current_version_number,
        )
    )
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Scheme version state is corrupted.",
        )
    return version


def _build_subscription_out_list(
    db: Session, organisation_id: uuid.UUID, scheme_id: uuid.UUID
) -> list[SchemeSubscriptionOut]:
    rows = db.execute(
        select(SchemeSubscription, MemberProfile)
        .join(MemberProfile, MemberProfile.id == SchemeSubscription.member_id)
        .where(
            SchemeSubscription.organisation_id == organisation_id,
            SchemeSubscription.scheme_id == scheme_id,
        )
        .order_by(SchemeSubscription.ticket_number.asc(), SchemeSubscription.enrolled_at.asc())
    ).all()
    return [
        SchemeSubscriptionOut(
            id=sub.id,
            organisation_id=sub.organisation_id,
            scheme_id=sub.scheme_id,
            member_id=sub.member_id,
            member_code=member.member_code,
            member_name=member.full_name,
            member_mobile=member.mobile_number,
            ticket_number=sub.ticket_number,
            status=sub.status,
            enrolled_at=sub.enrolled_at,
            notes=sub.notes,
        )
        for sub, member in rows
    ]


def _build_dues_out_list(
    db: Session,
    organisation_id: uuid.UUID,
    scheme_id: uuid.UUID,
    *,
    member_id: uuid.UUID | None = None,
    subscription_id: uuid.UUID | None = None,
) -> list[SubscriptionDueOut]:
    stmt = (
        select(SubscriptionDue, MemberProfile, SchemeSubscription)
        .join(MemberProfile, MemberProfile.id == SubscriptionDue.member_id)
        .join(SchemeSubscription, SchemeSubscription.id == SubscriptionDue.subscription_id)
        .where(
            SubscriptionDue.organisation_id == organisation_id,
            SubscriptionDue.scheme_id == scheme_id,
        )
    )
    if member_id is not None:
        stmt = stmt.where(SubscriptionDue.member_id == member_id)
    if subscription_id is not None:
        stmt = stmt.where(SubscriptionDue.subscription_id == subscription_id)
    stmt = stmt.order_by(
        SubscriptionDue.instalment_number.asc(),
        SchemeSubscription.ticket_number.asc(),
    )
    rows = db.execute(stmt).all()
    return [
        SubscriptionDueOut(
            id=due.id,
            organisation_id=due.organisation_id,
            scheme_id=due.scheme_id,
            subscription_id=due.subscription_id,
            instalment_id=due.instalment_id,
            member_id=due.member_id,
            member_code=member.member_code,
            member_name=member.full_name,
            ticket_number=sub.ticket_number,
            scheme_version_id=due.scheme_version_id,
            instalment_number=due.instalment_number,
            due_date=due.due_date,
            amount_due_inr=due.amount_due_inr,
            status=due.status,
        )
        for due, member, sub in rows
    ]


def _serialize_scheme_detail(db: Session, scheme: ChitScheme) -> ChitSchemeDetailOut:
    versions = list(
        db.scalars(
            select(ChitSchemeVersion)
            .where(ChitSchemeVersion.scheme_id == scheme.id)
            .order_by(ChitSchemeVersion.version_number.asc())
        )
    )
    current_version = next(
        (v for v in versions if v.version_number == scheme.current_version_number), versions[-1]
    )
    subscriptions = _build_subscription_out_list(db, scheme.organisation_id, scheme.id)
    enrolled_count = sum(1 for s in subscriptions if s.status != SubscriptionStatus.WITHDRAWN)
    instalments = list(
        db.scalars(
            select(SchemeInstalment)
            .where(SchemeInstalment.scheme_id == scheme.id)
            .order_by(SchemeInstalment.instalment_number.asc())
        )
    )
    dues_count = int(
        db.scalar(
            select(func.count(SubscriptionDue.id)).where(SubscriptionDue.scheme_id == scheme.id)
        )
        or 0
    )
    return ChitSchemeDetailOut(
        id=scheme.id,
        organisation_id=scheme.organisation_id,
        branch_id=scheme.branch_id,
        scheme_code=scheme.scheme_code,
        name=scheme.name,
        status=scheme.status,
        current_version_number=scheme.current_version_number,
        activated_at=scheme.activated_at,
        closed_at=scheme.closed_at,
        closure_reason=scheme.closure_reason,
        created_at=scheme.created_at,
        updated_at=scheme.updated_at,
        current_version=ChitSchemeVersionOut.model_validate(current_version),
        versions=[ChitSchemeVersionOut.model_validate(v) for v in versions],
        enrolled_count=enrolled_count,
        subscriptions=subscriptions,
        instalments=[SchemeInstalmentOut.model_validate(i) for i in instalments],
        dues_count=dues_count,
    )


def _apply_terms_to_version(version: ChitSchemeVersion, terms: SchemeTermsMixin) -> None:
    version.chit_value_inr = terms.chit_value_inr.quantize(Decimal("0.01"))
    version.monthly_instalment_inr = terms.monthly_instalment_inr.quantize(Decimal("0.01"))
    version.duration_months = terms.duration_months
    version.subscriber_count = terms.subscriber_count
    version.start_date = terms.start_date
    version.due_day_of_month = terms.due_day_of_month
    version.auction_day_of_month = terms.auction_day_of_month
    version.foreman_commission_percent = terms.foreman_commission_percent.quantize(Decimal("0.01"))
    version.admission_fee_inr = terms.admission_fee_inr.quantize(Decimal("0.01"))
    version.late_fee_percent = terms.late_fee_percent.quantize(Decimal("0.01"))
    version.min_bid_discount_percent = terms.min_bid_discount_percent.quantize(Decimal("0.01"))
    version.max_bid_discount_percent = terms.max_bid_discount_percent.quantize(Decimal("0.01"))
    version.pso_or_sanction_number = (
        terms.pso_or_sanction_number.strip() if terms.pso_or_sanction_number else None
    )
    version.allow_multiple_tickets_per_member = terms.allow_multiple_tickets_per_member


def _sync_dues_for_scheme(db: Session, scheme: ChitScheme) -> tuple[int, int]:
    """Ensure SubscriptionDue rows exist for all ACTIVE subscriptions and generated instalments."""
    active_subs = list(
        db.scalars(
            select(SchemeSubscription).where(
                SchemeSubscription.scheme_id == scheme.id,
                SchemeSubscription.status == SubscriptionStatus.ACTIVE,
            )
        )
    )
    instalments = list(
        db.scalars(
            select(SchemeInstalment)
            .where(SchemeInstalment.scheme_id == scheme.id)
            .order_by(SchemeInstalment.instalment_number.asc())
        )
    )
    if not active_subs or not instalments:
        existing_count = int(
            db.scalar(
                select(func.count(SubscriptionDue.id)).where(SubscriptionDue.scheme_id == scheme.id)
            )
            or 0
        )
        return 0, existing_count

    existing_pairs = set(
        db.execute(
            select(SubscriptionDue.subscription_id, SubscriptionDue.instalment_id).where(
                SubscriptionDue.scheme_id == scheme.id
            )
        ).all()
    )
    created_count = 0
    for sub in active_subs:
        for inst in instalments:
            if (sub.id, inst.id) not in existing_pairs:
                db.add(
                    SubscriptionDue(
                        organisation_id=scheme.organisation_id,
                        scheme_id=scheme.id,
                        subscription_id=sub.id,
                        instalment_id=inst.id,
                        member_id=sub.member_id,
                        scheme_version_id=inst.scheme_version_id,
                        instalment_number=inst.instalment_number,
                        due_date=inst.due_date,
                        base_due_amount_inr=inst.scheduled_amount_inr,
                        dividend_rebate_inr=Decimal("0.00"),
                        amount_due_inr=inst.scheduled_amount_inr,
                        status=DueStatus.PENDING,
                    )
                )
                created_count += 1
    db.flush()
    total_count = int(
        db.scalar(
            select(func.count(SubscriptionDue.id)).where(SubscriptionDue.scheme_id == scheme.id)
        )
        or 0
    )
    return created_count, total_count


def list_schemes(
    db: Session,
    *,
    ctx: TenantContext,
    search: str | None = None,
    scheme_status: SchemeStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> ChitSchemeListOut:
    """List company chit schemes with search, status filtering, and pagination."""
    filters = [
        ChitScheme.organisation_id == ctx.organisation.id,
        ChitSchemeVersion.version_number == ChitScheme.current_version_number,
    ]
    if scheme_status is not None:
        filters.append(ChitScheme.status == scheme_status)
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                ChitScheme.name.ilike(term),
                ChitScheme.scheme_code.ilike(term),
            )
        )

    total = int(
        db.scalar(
            select(func.count(ChitScheme.id))
            .join(ChitSchemeVersion, ChitSchemeVersion.scheme_id == ChitScheme.id)
            .where(*filters)
        )
        or 0
    )

    rows = db.execute(
        select(ChitScheme, ChitSchemeVersion)
        .join(ChitSchemeVersion, ChitSchemeVersion.scheme_id == ChitScheme.id)
        .where(*filters)
        .order_by(ChitScheme.created_at.desc(), ChitScheme.scheme_code.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    scheme_ids = [s.id for s, _ in rows]
    enrolled_counts: dict[uuid.UUID, int] = {}
    if scheme_ids:
        counts = db.execute(
            select(SchemeSubscription.scheme_id, func.count(SchemeSubscription.id))
            .where(
                SchemeSubscription.scheme_id.in_(scheme_ids),
                SchemeSubscription.status != SubscriptionStatus.WITHDRAWN,
            )
            .group_by(SchemeSubscription.scheme_id)
        ).all()
        enrolled_counts = {sid: int(cnt) for sid, cnt in counts}

    items = [
        ChitSchemeSummaryOut(
            id=scheme.id,
            organisation_id=scheme.organisation_id,
            branch_id=scheme.branch_id,
            scheme_code=scheme.scheme_code,
            name=scheme.name,
            status=scheme.status,
            current_version_number=scheme.current_version_number,
            chit_value_inr=version.chit_value_inr,
            monthly_instalment_inr=version.monthly_instalment_inr,
            duration_months=version.duration_months,
            subscriber_count=version.subscriber_count,
            enrolled_count=enrolled_counts.get(scheme.id, 0),
            start_date=version.start_date,
            due_day_of_month=version.due_day_of_month,
            foreman_commission_percent=version.foreman_commission_percent,
            activated_at=scheme.activated_at,
            closed_at=scheme.closed_at,
            created_at=scheme.created_at,
            updated_at=scheme.updated_at,
        )
        for scheme, version in rows
    ]
    return ChitSchemeListOut(items=items, total=total, page=page, page_size=page_size)


def create_scheme(
    db: Session, *, ctx: TenantContext, payload: SchemeCreateIn
) -> ChitSchemeDetailOut:
    """Create a DRAFT chit scheme and its initial unlocked version."""
    code = payload.scheme_code.strip().upper()
    existing = db.scalar(
        select(ChitScheme).where(
            ChitScheme.organisation_id == ctx.organisation.id,
            ChitScheme.scheme_code == code,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Scheme code '{code}' already exists in this company.",
        )

    _validate_branch_in_org(db, ctx.organisation.id, payload.branch_id)

    scheme = ChitScheme(
        organisation_id=ctx.organisation.id,
        branch_id=payload.branch_id,
        scheme_code=code,
        name=payload.name.strip(),
        status=SchemeStatus.DRAFT,
        current_version_number=1,
        created_by_user_id=ctx.user.id,
    )
    db.add(scheme)
    db.flush()

    version = ChitSchemeVersion(
        organisation_id=ctx.organisation.id,
        scheme_id=scheme.id,
        version_number=1,
        effective_from=payload.start_date,
        change_reason="Initial draft terms",
        is_locked=False,
        created_by_user_id=ctx.user.id,
        chit_value_inr=payload.chit_value_inr.quantize(Decimal("0.01")),
        monthly_instalment_inr=payload.monthly_instalment_inr.quantize(Decimal("0.01")),
        duration_months=payload.duration_months,
        subscriber_count=payload.subscriber_count,
        start_date=payload.start_date,
        due_day_of_month=payload.due_day_of_month,
        auction_day_of_month=payload.auction_day_of_month,
        foreman_commission_percent=payload.foreman_commission_percent.quantize(Decimal("0.01")),
        admission_fee_inr=payload.admission_fee_inr.quantize(Decimal("0.01")),
        late_fee_percent=payload.late_fee_percent.quantize(Decimal("0.01")),
        min_bid_discount_percent=payload.min_bid_discount_percent.quantize(Decimal("0.01")),
        max_bid_discount_percent=payload.max_bid_discount_percent.quantize(Decimal("0.01")),
        pso_or_sanction_number=(
            payload.pso_or_sanction_number.strip() if payload.pso_or_sanction_number else None
        ),
        allow_multiple_tickets_per_member=payload.allow_multiple_tickets_per_member,
    )
    db.add(version)
    db.flush()

    record_audit_event(
        db,
        event_type="SCHEME_CREATED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="chit_scheme",
        resource_id=str(scheme.id),
        details={
            "scheme_code": scheme.scheme_code,
            "name": scheme.name,
            "chit_value_inr": f"{version.chit_value_inr:.2f}",
            "monthly_instalment_inr": f"{version.monthly_instalment_inr:.2f}",
            "duration_months": version.duration_months,
        },
        ip_address=ctx.ip_address,
    )
    db.flush()
    detail = _serialize_scheme_detail(db, scheme)
    db.commit()
    return detail


def get_scheme_detail(
    db: Session, *, ctx: TenantContext, scheme_id: uuid.UUID
) -> ChitSchemeDetailOut:
    """Fetch complete detail of a tenant chit scheme."""
    scheme = _get_scheme_or_404(db, ctx.organisation.id, scheme_id)
    return _serialize_scheme_detail(db, scheme)


def update_draft_scheme(
    db: Session, *, ctx: TenantContext, scheme_id: uuid.UUID, payload: SchemeDraftUpdateIn
) -> ChitSchemeDetailOut:
    """Update a DRAFT scheme and its unlocked version 1. Rejects ACTIVE or CLOSED schemes."""
    scheme = _get_scheme_or_404(db, ctx.organisation.id, scheme_id, for_update=True)
    if scheme.status != SchemeStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Activated or closed schemes cannot be edited directly. "
                "Use versioned amendments on active schemes."
            ),
        )
    version = _get_current_version(db, scheme)
    if version.is_locked:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Current scheme version is locked and cannot be edited in place.",
        )

    _validate_branch_in_org(db, ctx.organisation.id, payload.branch_id)

    active_subs = list(
        db.scalars(
            select(SchemeSubscription).where(
                SchemeSubscription.scheme_id == scheme.id,
                SchemeSubscription.status != SubscriptionStatus.WITHDRAWN,
            )
        )
    )
    if len(active_subs) > payload.subscriber_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Cannot reduce subscriber_count below currently enrolled count "
                f"({len(active_subs)})."
            ),
        )
    max_ticket = max((s.ticket_number for s in active_subs), default=0)
    if max_ticket > payload.subscriber_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(f"Cannot reduce subscriber_count below allocated ticket #{max_ticket}."),
        )
    if not payload.allow_multiple_tickets_per_member:
        seen_members: set[uuid.UUID] = set()
        for sub in active_subs:
            if sub.member_id in seen_members:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "Cannot disallow multiple tickets per member while duplicate member "
                        "subscriptions exist in this draft."
                    ),
                )
            seen_members.add(sub.member_id)

    scheme.name = payload.name.strip()
    scheme.branch_id = payload.branch_id
    version.effective_from = payload.start_date
    _apply_terms_to_version(version, payload)

    record_audit_event(
        db,
        event_type="SCHEME_DRAFT_UPDATED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="chit_scheme",
        resource_id=str(scheme.id),
        details={
            "scheme_code": scheme.scheme_code,
            "version_number": version.version_number,
            "chit_value_inr": f"{version.chit_value_inr:.2f}",
        },
        ip_address=ctx.ip_address,
    )
    db.flush()
    detail = _serialize_scheme_detail(db, scheme)
    db.commit()
    return detail


def activate_scheme(
    db: Session, *, ctx: TenantContext, scheme_id: uuid.UUID
) -> ChitSchemeDetailOut:
    """Activate a DRAFT scheme, lock v1, generate monthly instalments and initial member dues."""
    scheme = _get_scheme_or_404(db, ctx.organisation.id, scheme_id, for_update=True)
    if scheme.status != SchemeStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only DRAFT schemes can be activated (current status: {scheme.status.value}).",
        )
    version = _get_current_version(db, scheme)
    version.is_locked = True
    scheme.status = SchemeStatus.ACTIVE
    scheme.activated_at = datetime.now(UTC)

    existing_instalments = list(
        db.scalars(select(SchemeInstalment).where(SchemeInstalment.scheme_id == scheme.id))
    )
    if not existing_instalments:
        for num in range(1, version.duration_months + 1):
            db.add(
                SchemeInstalment(
                    organisation_id=scheme.organisation_id,
                    scheme_id=scheme.id,
                    scheme_version_id=version.id,
                    instalment_number=num,
                    due_date=_compute_due_date_for_cycle(
                        version.start_date, version.due_day_of_month, num
                    ),
                    scheduled_amount_inr=version.monthly_instalment_inr,
                    status=InstalmentStatus.UPCOMING,
                )
            )
    db.flush()

    created_dues, total_dues = _sync_dues_for_scheme(db, scheme)
    record_audit_event(
        db,
        event_type="SCHEME_ACTIVATED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="chit_scheme",
        resource_id=str(scheme.id),
        details={
            "scheme_code": scheme.scheme_code,
            "version_number": version.version_number,
            "instalments_generated": version.duration_months,
            "member_dues_generated": created_dues,
            "total_dues_count": total_dues,
        },
        ip_address=ctx.ip_address,
    )
    db.flush()
    detail = _serialize_scheme_detail(db, scheme)
    db.commit()
    return detail


def amend_active_scheme(
    db: Session, *, ctx: TenantContext, scheme_id: uuid.UUID, payload: SchemeAmendmentIn
) -> ChitSchemeDetailOut:
    """Create a new locked amendment version on an ACTIVE scheme, preserving past records."""
    scheme = _get_scheme_or_404(db, ctx.organisation.id, scheme_id, for_update=True)
    if scheme.status != SchemeStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only ACTIVE schemes can receive versioned amendments.",
        )

    prev_version = _get_current_version(db, scheme)
    prev_version.is_locked = True

    active_subs = list(
        db.scalars(
            select(SchemeSubscription).where(
                SchemeSubscription.scheme_id == scheme.id,
                SchemeSubscription.status != SubscriptionStatus.WITHDRAWN,
            )
        )
    )
    if len(active_subs) > payload.subscriber_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot amend subscriber_count below active enrolled count ({len(active_subs)})."
            ),
        )
    max_ticket = max((s.ticket_number for s in active_subs), default=0)
    if max_ticket > payload.subscriber_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot amend subscriber_count below allocated ticket #{max_ticket}.",
        )
    if not payload.allow_multiple_tickets_per_member:
        seen_members: set[uuid.UUID] = set()
        for sub in active_subs:
            if sub.member_id in seen_members:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot disallow multiple tickets while duplicate member tickets exist.",
                )
            seen_members.add(sub.member_id)

    instalments = list(
        db.scalars(
            select(SchemeInstalment)
            .where(SchemeInstalment.scheme_id == scheme.id)
            .order_by(SchemeInstalment.instalment_number.asc())
        )
    )
    preserved_max_num = max(
        (
            inst.instalment_number
            for inst in instalments
            if inst.due_date < payload.effective_from or inst.status != InstalmentStatus.UPCOMING
        ),
        default=0,
    )
    if payload.duration_months < preserved_max_num:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot reduce duration_months below historical/locked cycle #{preserved_max_num}."
            ),
        )

    new_version_num = scheme.current_version_number + 1
    new_version = ChitSchemeVersion(
        organisation_id=scheme.organisation_id,
        scheme_id=scheme.id,
        version_number=new_version_num,
        effective_from=payload.effective_from,
        change_reason=payload.change_reason.strip(),
        is_locked=True,
        created_by_user_id=ctx.user.id,
        chit_value_inr=payload.chit_value_inr.quantize(Decimal("0.01")),
        monthly_instalment_inr=payload.monthly_instalment_inr.quantize(Decimal("0.01")),
        duration_months=payload.duration_months,
        subscriber_count=payload.subscriber_count,
        start_date=payload.start_date,
        due_day_of_month=payload.due_day_of_month,
        auction_day_of_month=payload.auction_day_of_month,
        foreman_commission_percent=payload.foreman_commission_percent.quantize(Decimal("0.01")),
        admission_fee_inr=payload.admission_fee_inr.quantize(Decimal("0.01")),
        late_fee_percent=payload.late_fee_percent.quantize(Decimal("0.01")),
        min_bid_discount_percent=payload.min_bid_discount_percent.quantize(Decimal("0.01")),
        max_bid_discount_percent=payload.max_bid_discount_percent.quantize(Decimal("0.01")),
        pso_or_sanction_number=(
            payload.pso_or_sanction_number.strip() if payload.pso_or_sanction_number else None
        ),
        allow_multiple_tickets_per_member=payload.allow_multiple_tickets_per_member,
    )
    db.add(new_version)
    scheme.current_version_number = new_version_num
    db.flush()

    updated_future_cycles = 0
    for inst in instalments:
        if inst.instalment_number > payload.duration_months:
            # Future unreached UPCOMING cycles beyond shortened duration are cancelled cleanly.
            db.delete(inst)
            continue
        if inst.due_date >= payload.effective_from and inst.status == InstalmentStatus.UPCOMING:
            inst.scheme_version_id = new_version.id
            inst.due_date = _compute_due_date_for_cycle(
                payload.start_date, payload.due_day_of_month, inst.instalment_number
            )
            inst.scheduled_amount_inr = new_version.monthly_instalment_inr
            updated_future_cycles += 1
            dues_for_inst = list(
                db.scalars(
                    select(SubscriptionDue).where(
                        SubscriptionDue.instalment_id == inst.id,
                        SubscriptionDue.status == DueStatus.PENDING,
                    )
                )
            )
            for due in dues_for_inst:
                due.scheme_version_id = new_version.id
                due.due_date = inst.due_date
                due.base_due_amount_inr = new_version.monthly_instalment_inr
                due.amount_due_inr = max(
                    Decimal("0.00"),
                    new_version.monthly_instalment_inr - Decimal(due.dividend_rebate_inr),
                )

    existing_max_num = max((inst.instalment_number for inst in instalments), default=0)
    for num in range(existing_max_num + 1, payload.duration_months + 1):
        db.add(
            SchemeInstalment(
                organisation_id=scheme.organisation_id,
                scheme_id=scheme.id,
                scheme_version_id=new_version.id,
                instalment_number=num,
                due_date=_compute_due_date_for_cycle(
                    payload.start_date, payload.due_day_of_month, num
                ),
                scheduled_amount_inr=new_version.monthly_instalment_inr,
                status=InstalmentStatus.UPCOMING,
            )
        )
    db.flush()

    _sync_dues_for_scheme(db, scheme)
    record_audit_event(
        db,
        event_type="SCHEME_AMENDED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="chit_scheme",
        resource_id=str(scheme.id),
        details={
            "scheme_code": scheme.scheme_code,
            "from_version": prev_version.version_number,
            "to_version": new_version_num,
            "effective_from": payload.effective_from.isoformat(),
            "change_reason": payload.change_reason.strip(),
            "updated_future_cycles": updated_future_cycles,
        },
        ip_address=ctx.ip_address,
    )
    db.flush()
    detail = _serialize_scheme_detail(db, scheme)
    db.commit()
    return detail


def close_scheme(
    db: Session, *, ctx: TenantContext, scheme_id: uuid.UUID, payload: SchemeCloseIn
) -> ChitSchemeDetailOut:
    """Close an ACTIVE chit scheme and transition active subscriptions to COMPLETED."""
    scheme = _get_scheme_or_404(db, ctx.organisation.id, scheme_id, for_update=True)
    if scheme.status != SchemeStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only ACTIVE schemes can be closed.",
        )
    scheme.status = SchemeStatus.CLOSED
    scheme.closed_at = datetime.now(UTC)
    scheme.closure_reason = payload.closure_reason.strip()

    active_subs = list(
        db.scalars(
            select(SchemeSubscription).where(
                SchemeSubscription.scheme_id == scheme.id,
                SchemeSubscription.status == SubscriptionStatus.ACTIVE,
            )
        )
    )
    for sub in active_subs:
        sub.status = SubscriptionStatus.COMPLETED

    record_audit_event(
        db,
        event_type="SCHEME_CLOSED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="chit_scheme",
        resource_id=str(scheme.id),
        details={
            "scheme_code": scheme.scheme_code,
            "closure_reason": scheme.closure_reason,
            "completed_subscriptions": len(active_subs),
        },
        ip_address=ctx.ip_address,
    )
    db.flush()
    detail = _serialize_scheme_detail(db, scheme)
    db.commit()
    return detail


def enrol_member_in_scheme(
    db: Session, *, ctx: TenantContext, scheme_id: uuid.UUID, payload: SchemeEnrolIn
) -> ChitSchemeDetailOut:
    """Enrol an ACTIVE member of the same organisation into a DRAFT or ACTIVE scheme."""
    scheme = _get_scheme_or_404(db, ctx.organisation.id, scheme_id, for_update=True)
    if scheme.status == SchemeStatus.CLOSED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot enrol members into a closed scheme.",
        )
    version = _get_current_version(db, scheme)

    member = db.scalar(
        select(MemberProfile).where(
            MemberProfile.id == payload.member_id,
            MemberProfile.organisation_id == ctx.organisation.id,
        )
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member profile not found in this organisation.",
        )
    if member.status != MemberStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only ACTIVE members can be enrolled into a chit scheme.",
        )

    active_subs = list(
        db.scalars(
            select(SchemeSubscription).where(
                SchemeSubscription.scheme_id == scheme.id,
                SchemeSubscription.status != SubscriptionStatus.WITHDRAWN,
            )
        )
    )
    if len(active_subs) >= version.subscriber_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="All subscriber ticket slots in this scheme are already allocated.",
        )

    if not version.allow_multiple_tickets_per_member and any(
        sub.member_id == member.id for sub in active_subs
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Member is already enrolled in this scheme and duplicate tickets are disabled.",
        )

    used_tickets = {sub.ticket_number for sub in active_subs}
    if payload.ticket_number is not None:
        if payload.ticket_number > version.subscriber_count:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"ticket_number must be between 1 and {version.subscriber_count}.",
            )
        if payload.ticket_number in used_tickets:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Ticket #{payload.ticket_number} is already allocated.",
            )
        assigned_ticket = payload.ticket_number
    else:
        available = [n for n in range(1, version.subscriber_count + 1) if n not in used_tickets]
        assigned_ticket = available[0]

    subscription = SchemeSubscription(
        organisation_id=ctx.organisation.id,
        scheme_id=scheme.id,
        member_id=member.id,
        ticket_number=assigned_ticket,
        status=SubscriptionStatus.ACTIVE,
        enrolled_by_user_id=ctx.user.id,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(subscription)
    db.flush()

    created_dues = 0
    if scheme.status == SchemeStatus.ACTIVE:
        created_dues, _ = _sync_dues_for_scheme(db, scheme)

    record_audit_event(
        db,
        event_type="SCHEME_MEMBER_ENROLLED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="scheme_subscription",
        resource_id=str(subscription.id),
        details={
            "scheme_id": str(scheme.id),
            "scheme_code": scheme.scheme_code,
            "member_id": str(member.id),
            "member_code": member.member_code,
            "ticket_number": assigned_ticket,
            "dues_generated": created_dues,
        },
        ip_address=ctx.ip_address,
    )
    db.flush()
    detail = _serialize_scheme_detail(db, scheme)
    db.commit()
    return detail


def withdraw_draft_subscription(
    db: Session, *, ctx: TenantContext, scheme_id: uuid.UUID, subscription_id: uuid.UUID
) -> ChitSchemeDetailOut:
    """Withdraw an enrolled ticket strictly while the scheme is in DRAFT status."""
    scheme = _get_scheme_or_404(db, ctx.organisation.id, scheme_id, for_update=True)
    if scheme.status != SchemeStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Subscriptions cannot be withdrawn once a scheme is activated.",
        )
    sub = db.scalar(
        select(SchemeSubscription).where(
            SchemeSubscription.id == subscription_id,
            SchemeSubscription.scheme_id == scheme.id,
            SchemeSubscription.organisation_id == ctx.organisation.id,
        )
    )
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found.")
    if sub.status == SubscriptionStatus.WITHDRAWN:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Subscription is already withdrawn."
        )
    sub.status = SubscriptionStatus.WITHDRAWN

    record_audit_event(
        db,
        event_type="SCHEME_SUBSCRIPTION_WITHDRAWN",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="scheme_subscription",
        resource_id=str(sub.id),
        details={
            "scheme_id": str(scheme.id),
            "member_id": str(sub.member_id),
            "ticket_number": sub.ticket_number,
        },
        ip_address=ctx.ip_address,
    )
    db.flush()
    detail = _serialize_scheme_detail(db, scheme)
    db.commit()
    return detail


def generate_scheme_member_dues(
    db: Session, *, ctx: TenantContext, scheme_id: uuid.UUID
) -> DuesGenerationOut:
    """Explicitly generate missing member-wise instalment dues for an active scheme."""
    scheme = _get_scheme_or_404(db, ctx.organisation.id, scheme_id, for_update=True)
    if scheme.status != SchemeStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dues can only be generated for ACTIVE schemes.",
        )
    created_count, total_count = _sync_dues_for_scheme(db, scheme)
    record_audit_event(
        db,
        event_type="SCHEME_DUES_GENERATED",
        organisation_id=ctx.organisation.id,
        actor_user_id=ctx.user.id,
        actor_role=ctx.membership.role.value,
        resource_type="chit_scheme",
        resource_id=str(scheme.id),
        details={
            "scheme_code": scheme.scheme_code,
            "created_count": created_count,
            "total_dues_count": total_count,
        },
        ip_address=ctx.ip_address,
    )
    db.flush()
    out = DuesGenerationOut(
        scheme_id=scheme.id,
        created_count=created_count,
        total_dues_count=total_count,
    )
    db.commit()
    return out


def list_scheme_dues(
    db: Session,
    *,
    ctx: TenantContext,
    scheme_id: uuid.UUID,
    instalment_number: int | None = None,
    member_id: uuid.UUID | None = None,
) -> list[SubscriptionDueOut]:
    """List member-wise instalment dues for a scheme (optionally filtered)."""
    _get_scheme_or_404(db, ctx.organisation.id, scheme_id)
    dues = _build_dues_out_list(db, ctx.organisation.id, scheme_id, member_id=member_id)
    if instalment_number is not None:
        dues = [d for d in dues if d.instalment_number == instalment_number]
    return dues


def _build_member_scheme_card(
    db: Session, sub: SchemeSubscription, scheme: ChitScheme, version: ChitSchemeVersion
) -> MemberSchemeCardOut:
    dues = list(
        db.scalars(
            select(SubscriptionDue)
            .where(SubscriptionDue.subscription_id == sub.id)
            .order_by(SubscriptionDue.instalment_number.asc())
        )
    )
    pending_dues = [d for d in dues if d.status == DueStatus.PENDING]
    next_due = pending_dues[0] if pending_dues else None
    return MemberSchemeCardOut(
        subscription_id=sub.id,
        scheme_id=scheme.id,
        scheme_code=scheme.scheme_code,
        scheme_name=scheme.name,
        scheme_status=scheme.status,
        subscription_status=sub.status,
        ticket_number=sub.ticket_number,
        chit_value_inr=version.chit_value_inr,
        monthly_instalment_inr=version.monthly_instalment_inr,
        duration_months=version.duration_months,
        start_date=version.start_date,
        due_day_of_month=version.due_day_of_month,
        next_due_date=next_due.due_date if next_due else None,
        next_due_amount_inr=next_due.amount_due_inr if next_due else None,
        pending_dues_count=len(pending_dues),
        total_dues_count=len(dues),
    )


def list_member_own_schemes(db: Session, *, ctx: TenantContext) -> list[MemberSchemeCardOut]:
    """Return read-only scheme subscriptions belonging strictly to the authenticated member."""
    member = db.scalar(
        select(MemberProfile).where(
            MemberProfile.organisation_id == ctx.organisation.id,
            MemberProfile.user_id == ctx.user.id,
        )
    )
    if member is None:
        return []
    rows = db.execute(
        select(SchemeSubscription, ChitScheme, ChitSchemeVersion)
        .join(ChitScheme, ChitScheme.id == SchemeSubscription.scheme_id)
        .join(
            ChitSchemeVersion,
            (ChitSchemeVersion.scheme_id == ChitScheme.id)
            & (ChitSchemeVersion.version_number == ChitScheme.current_version_number),
        )
        .where(
            SchemeSubscription.organisation_id == ctx.organisation.id,
            SchemeSubscription.member_id == member.id,
            SchemeSubscription.status != SubscriptionStatus.WITHDRAWN,
        )
        .order_by(ChitScheme.created_at.desc(), SchemeSubscription.ticket_number.asc())
    ).all()
    return [_build_member_scheme_card(db, sub, scheme, ver) for sub, scheme, ver in rows]


def get_member_own_scheme_detail(
    db: Session, *, ctx: TenantContext, subscription_id: uuid.UUID
) -> MemberSchemeDetailOut:
    """Return read-only scheme terms and own dues for a member's subscription."""
    member = db.scalar(
        select(MemberProfile).where(
            MemberProfile.organisation_id == ctx.organisation.id,
            MemberProfile.user_id == ctx.user.id,
        )
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Member profile not found."
        )
    sub = db.scalar(
        select(SchemeSubscription).where(
            SchemeSubscription.id == subscription_id,
            SchemeSubscription.organisation_id == ctx.organisation.id,
        )
    )
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Scheme subscription not found."
        )
    if sub.member_id != member.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Members can only inspect their own chit scheme subscriptions.",
        )
    scheme = _get_scheme_or_404(db, ctx.organisation.id, sub.scheme_id)
    version = _get_current_version(db, scheme)
    card = _build_member_scheme_card(db, sub, scheme, version)
    dues = _build_dues_out_list(
        db,
        ctx.organisation.id,
        scheme.id,
        member_id=member.id,
        subscription_id=sub.id,
    )
    return MemberSchemeDetailOut(
        card=card,
        current_version=ChitSchemeVersionOut.model_validate(version),
        dues=dues,
    )


def list_agent_assigned_member_schemes(
    db: Session, *, ctx: TenantContext, member_id: uuid.UUID
) -> list[MemberSchemeCardOut]:
    """Return read-only scheme cards for an agent's assigned member; reject unassigned with 403."""
    agent = db.scalar(
        select(AgentProfile).where(
            AgentProfile.organisation_id == ctx.organisation.id,
            AgentProfile.user_id == ctx.user.id,
        )
    )
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active collection agent profile required.",
        )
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
            detail="Agents can only view schemes for members assigned to them.",
        )
    rows = db.execute(
        select(SchemeSubscription, ChitScheme, ChitSchemeVersion)
        .join(ChitScheme, ChitScheme.id == SchemeSubscription.scheme_id)
        .join(
            ChitSchemeVersion,
            (ChitSchemeVersion.scheme_id == ChitScheme.id)
            & (ChitSchemeVersion.version_number == ChitScheme.current_version_number),
        )
        .where(
            SchemeSubscription.organisation_id == ctx.organisation.id,
            SchemeSubscription.member_id == member.id,
            SchemeSubscription.status != SubscriptionStatus.WITHDRAWN,
        )
        .order_by(ChitScheme.created_at.desc(), SchemeSubscription.ticket_number.asc())
    ).all()
    return [_build_member_scheme_card(db, sub, scheme, ver) for sub, scheme, ver in rows]
