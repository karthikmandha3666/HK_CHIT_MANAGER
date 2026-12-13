"""Member self-service portal endpoints (strictly scoped to own profile)."""

import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.rbac import Permission
from app.core.tenancy import AuthContext, TenantContext, get_current_auth, require_permission
from app.db.session import get_db
from app.schemas.auth import MembershipSummaryOut
from app.schemas.directory import MemberSelfProfileOut
from app.schemas.ledger import (
    ApprovedPaymentListOut,
    MemberNotificationListOut,
    MemberNotificationOut,
    PaymentReceiptListOut,
    ReceiptVerificationOut,
)
from app.schemas.member_portal import (
    MemberDashboardOut,
    MemberSelfUpdateIn,
    MemberSupportOut,
)
from app.schemas.scheme import MemberSchemeCardOut, MemberSchemeDetailOut
from app.services.auth_service import get_user_memberships
from app.services.directory_service import (
    get_member_profile_by_id_for_member,
    get_member_self_profile,
)
from app.services.ledger_service import get_receipt_pdf_bytes, verify_receipt_by_code
from app.services.member_portal_service import (
    get_member_dashboard,
    get_member_support_info,
    list_member_notifications,
    list_member_own_approved_payments,
    list_member_own_receipts,
    mark_all_member_notifications_read,
    mark_member_notification_read,
    update_member_self_profile,
)
from app.services.scheme_service import get_member_own_scheme_detail, list_member_own_schemes

router = APIRouter(prefix="/member", tags=["member-portal"])


@router.get("/dashboard", response_model=MemberDashboardOut)
def get_my_dashboard(
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_FINANCIALS)),
    db: Session = Depends(get_db),
) -> MemberDashboardOut:
    """Member mobile-first dashboard KPIs, upcoming due, notifications & recent receipts."""
    return get_member_dashboard(db, ctx)


@router.get("/profile", response_model=MemberSelfProfileOut)
def get_my_member_profile(
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_MEMBER_PROFILE)),
    db: Session = Depends(get_db),
) -> MemberSelfProfileOut:
    """Return the authenticated member's own profile in the active company."""
    return get_member_self_profile(db, ctx=ctx)


@router.patch("/profile", response_model=MemberSelfProfileOut)
def patch_my_member_profile(
    payload: MemberSelfUpdateIn,
    ctx: TenantContext = Depends(require_permission(Permission.UPDATE_OWN_MEMBER_PROFILE)),
    db: Session = Depends(get_db),
) -> MemberSelfProfileOut:
    """Allow an active member to update safe self-service contact & nominee fields."""
    return update_member_self_profile(db, ctx, payload)


@router.get("/profiles/{member_id}", response_model=MemberSelfProfileOut)
def get_member_profile_by_id(
    member_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_MEMBER_PROFILE)),
    db: Session = Depends(get_db),
) -> MemberSelfProfileOut:
    """Explicitly restrict a member from viewing another member's profile ID."""
    return get_member_profile_by_id_for_member(db, ctx=ctx, member_id=member_id)


@router.get("/companies", response_model=list[MembershipSummaryOut])
def get_my_company_relationships(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[MembershipSummaryOut]:
    """List all company relationships belonging to the authenticated user."""
    return get_user_memberships(db, auth.user.id)


@router.get("/schemes", response_model=list[MemberSchemeCardOut])
def get_my_chit_schemes(
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_SCHEMES)),
    db: Session = Depends(get_db),
) -> list[MemberSchemeCardOut]:
    """List read-only chit scheme subscriptions belonging strictly to the member."""
    return list_member_own_schemes(db, ctx=ctx)


@router.get("/schemes/{subscription_id}", response_model=MemberSchemeDetailOut)
def get_my_chit_scheme_detail(
    subscription_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_SCHEMES)),
    db: Session = Depends(get_db),
) -> MemberSchemeDetailOut:
    """View own ticket terms and generated instalment schedule/dues."""
    return get_member_own_scheme_detail(db, ctx=ctx, subscription_id=subscription_id)


@router.get("/approved-payments", response_model=ApprovedPaymentListOut)
def get_my_approved_payments(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_FINANCIALS)),
    db: Session = Depends(get_db),
) -> ApprovedPaymentListOut:
    """List verified approved payment history strictly for the authenticated member."""
    return list_member_own_approved_payments(db, ctx, page=page, page_size=page_size)


@router.get("/receipts", response_model=PaymentReceiptListOut)
def get_my_receipts(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_RECEIPTS)),
    db: Session = Depends(get_db),
) -> PaymentReceiptListOut:
    """List official receipts issued to the authenticated member."""
    return list_member_own_receipts(db, ctx, page=page, page_size=page_size)


@router.get("/receipts/verify", response_model=ReceiptVerificationOut)
def verify_my_receipt(
    code: str = Query(..., min_length=3, max_length=64),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_RECEIPTS)),
    db: Session = Depends(get_db),
) -> ReceiptVerificationOut:
    """Verify authenticity of the authenticated member's own receipt by verification code."""
    return verify_receipt_by_code(db, ctx, code)


@router.get("/receipts/{receipt_id}/pdf")
def download_my_receipt_pdf(
    receipt_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_RECEIPTS)),
    db: Session = Depends(get_db),
) -> Response:
    """Download PDF receipt belonging strictly to the authenticated member."""
    pdf_bytes, filename = get_receipt_pdf_bytes(db, ctx, receipt_id, enforce_member_ownership=True)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/notifications", response_model=MemberNotificationListOut)
def get_my_notifications(
    unread_only: bool = False,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_NOTIFICATIONS)),
    db: Session = Depends(get_db),
) -> MemberNotificationListOut:
    """List in-app notifications strictly for the authenticated member."""
    return list_member_notifications(db, ctx, unread_only=unread_only)


@router.post("/notifications/{notification_id}/read", response_model=MemberNotificationOut)
def read_my_notification(
    notification_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_NOTIFICATIONS)),
    db: Session = Depends(get_db),
) -> MemberNotificationOut:
    """Mark one own notification as read."""
    return mark_member_notification_read(db, ctx, notification_id)


@router.post("/notifications/read-all", response_model=MemberNotificationListOut)
def read_all_my_notifications(
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_NOTIFICATIONS)),
    db: Session = Depends(get_db),
) -> MemberNotificationListOut:
    """Mark all own notifications as read."""
    return mark_all_member_notifications_read(db, ctx)


@router.get("/support", response_model=MemberSupportOut)
def get_my_support_contacts(
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_OWN_MEMBER_PROFILE)),
    db: Session = Depends(get_db),
) -> MemberSupportOut:
    """Return active chit company support details and platform technology disclaimer."""
    return get_member_support_info(db, ctx)
