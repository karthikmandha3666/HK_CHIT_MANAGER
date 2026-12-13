"""Phase 7 API endpoints for cash handovers, discrepancies, bank reconciliation, and reports."""

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.rbac import Permission
from app.core.tenancy import TenantContext, require_permission
from app.db.session import get_db
from app.models.enums import CashHandoverStatus, DiscrepancyStatus, PaymentMode
from app.schemas.reconciliation import (
    AgentCollectionReportOut,
    BankReconcileCreateIn,
    BankReconciliationOut,
    CashDiscrepancyListOut,
    CashDiscrepancyOut,
    CashHandoverCreateIn,
    CashHandoverListOut,
    CashHandoverOut,
    CashHandoverVerifyIn,
    DailyCollectionReportOut,
    DiscrepancyUpdateIn,
    EligibleCashSlipOut,
    MemberOutstandingDuesReportOut,
    MonthlyCollectionReportOut,
    ReceiptRegisterReportOut,
    RejectedReversedReportOut,
    SchemeCollectionReportOut,
    SettlementTrackingListOut,
)
from app.services.reconciliation_service import (
    create_cash_handover,
    list_cash_discrepancies,
    list_cash_handovers,
    list_eligible_cash_slips,
    list_settlement_tracking,
    reconcile_bank_payment,
    update_cash_discrepancy,
    verify_cash_handover,
)
from app.services.reporting_service import (
    ReportKind,
    export_report_file,
    get_agent_collection_report,
    get_daily_collection_report,
    get_member_outstanding_dues_report,
    get_monthly_collection_report,
    get_receipt_register_report,
    get_rejected_reversed_report,
    get_scheme_collection_report,
)

router = APIRouter(tags=["reconciliation-and-reports"])


# ---------------------------------------------------------------------------
# Collection Agent & Admin Cash Handover Endpoints
# ---------------------------------------------------------------------------


@router.get("/agent/cash-handovers/eligible-slips", response_model=list[EligibleCashSlipOut])
def agent_eligible_cash_slips(
    ctx: TenantContext = Depends(require_permission(Permission.SUBMIT_CASH_HANDOVER)),
    db: Session = Depends(get_db),
) -> list[EligibleCashSlipOut]:
    """List agent CASH slips not yet grouped into an active handover batch."""
    return list_eligible_cash_slips(db, ctx)


@router.post(
    "/agent/cash-handovers",
    response_model=CashHandoverOut,
    status_code=status.HTTP_201_CREATED,
)
def agent_create_cash_handover(
    payload: CashHandoverCreateIn,
    request: Request,
    ctx: TenantContext = Depends(require_permission(Permission.SUBMIT_CASH_HANDOVER)),
    db: Session = Depends(get_db),
) -> CashHandoverOut:
    """Create a cash handover batch for the authenticated agent."""
    ip = request.client.host if request.client else None
    return create_cash_handover(db, ctx, payload, ip_address=ip)


@router.get("/agent/cash-handovers", response_model=CashHandoverListOut)
def agent_list_cash_handovers(
    status_filter: CashHandoverStatus | None = Query(default=None, alias="status"),
    ctx: TenantContext = Depends(require_permission(Permission.SUBMIT_CASH_HANDOVER)),
    db: Session = Depends(get_db),
) -> CashHandoverListOut:
    """List handover batches submitted by the authenticated collection agent."""
    return list_cash_handovers(db, ctx, status_filter=status_filter)


# ---------------------------------------------------------------------------
# Company Admin Cash Handovers & Discrepancies
# ---------------------------------------------------------------------------


@router.get("/company/cash-handovers/eligible-slips", response_model=list[EligibleCashSlipOut])
def company_eligible_cash_slips(
    agent_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_RECONCILIATION)),
    db: Session = Depends(get_db),
) -> list[EligibleCashSlipOut]:
    """List un-handed CASH slips across company agents."""
    return list_eligible_cash_slips(db, ctx, agent_id=agent_id, branch_id=branch_id)


@router.post(
    "/company/cash-handovers",
    response_model=CashHandoverOut,
    status_code=status.HTTP_201_CREATED,
)
def company_create_cash_handover(
    payload: CashHandoverCreateIn,
    request: Request,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_RECONCILIATION)),
    db: Session = Depends(get_db),
) -> CashHandoverOut:
    """Create a cash handover batch on behalf of a company collection agent."""
    ip = request.client.host if request.client else None
    return create_cash_handover(db, ctx, payload, ip_address=ip)


@router.get("/company/cash-handovers", response_model=CashHandoverListOut)
def company_list_cash_handovers(
    status_filter: CashHandoverStatus | None = Query(default=None, alias="status"),
    branch_id: uuid.UUID | None = None,
    agent_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_RECONCILIATION)),
    db: Session = Depends(get_db),
) -> CashHandoverListOut:
    """List cash handover batches filterable by status, agent, branch, and date."""
    return list_cash_handovers(
        db,
        ctx,
        status_filter=status_filter,
        branch_id=branch_id,
        agent_id=agent_id,
        from_date=from_date,
        to_date=to_date,
    )


@router.post("/company/cash-handovers/{handover_id}/verify", response_model=CashHandoverOut)
def company_verify_cash_handover(
    handover_id: uuid.UUID,
    payload: CashHandoverVerifyIn,
    request: Request,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_RECONCILIATION)),
    db: Session = Depends(get_db),
) -> CashHandoverOut:
    """Verify physical cash handover batch, record variance discrepancy, or reject batch."""
    ip = request.client.host if request.client else None
    return verify_cash_handover(db, ctx, handover_id, payload, ip_address=ip)


@router.get("/company/cash-discrepancies", response_model=CashDiscrepancyListOut)
def company_list_cash_discrepancies(
    status_filter: DiscrepancyStatus | None = Query(default=None, alias="status"),
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_RECONCILIATION)),
    db: Session = Depends(get_db),
) -> CashDiscrepancyListOut:
    """List recorded cash discrepancies and adjustment history."""
    return list_cash_discrepancies(db, ctx, status_filter=status_filter)


@router.patch("/company/cash-discrepancies/{discrepancy_id}", response_model=CashDiscrepancyOut)
def company_update_cash_discrepancy(
    discrepancy_id: uuid.UUID,
    payload: DiscrepancyUpdateIn,
    request: Request,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_RECONCILIATION)),
    db: Session = Depends(get_db),
) -> CashDiscrepancyOut:
    """Adjust or resolve a cash discrepancy while appending full immutable history."""
    ip = request.client.host if request.client else None
    return update_cash_discrepancy(db, ctx, discrepancy_id, payload, ip_address=ip)


# ---------------------------------------------------------------------------
# Bank Reconciliation & Settlement Status Tracking
# ---------------------------------------------------------------------------


@router.post(
    "/company/bank-reconciliations",
    response_model=BankReconciliationOut,
    status_code=status.HTTP_201_CREATED,
)
def company_reconcile_bank_payment(
    payload: BankReconcileCreateIn,
    request: Request,
    ctx: TenantContext = Depends(require_permission(Permission.MANAGE_RECONCILIATION)),
    db: Session = Depends(get_db),
) -> BankReconciliationOut:
    """Match an approved payment once to a bank statement settlement reference."""
    ip = request.client.host if request.client else None
    return reconcile_bank_payment(db, ctx, payload, ip_address=ip)


@router.get("/company/settlement-tracking", response_model=SettlementTrackingListOut)
def company_settlement_tracking(
    payment_mode: PaymentMode | None = None,
    branch_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    tracking_status: str | None = None,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_RECONCILIATION)),
    db: Session = Depends(get_db),
) -> SettlementTrackingListOut:
    """Track payment approval separately from bank settlement / handover verification."""
    return list_settlement_tracking(
        db,
        ctx,
        payment_mode=payment_mode,
        branch_id=branch_id,
        from_date=from_date,
        to_date=to_date,
        tracking_status=tracking_status,
    )


# ---------------------------------------------------------------------------
# Financial & Compliance Reports + CSV/PDF Exports
# ---------------------------------------------------------------------------


@router.get("/company/reports/daily-collections", response_model=DailyCollectionReportOut)
def company_report_daily(
    report_date: date = Query(default_factory=date.today),
    branch_id: uuid.UUID | None = None,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_COMPANY_REPORTS)),
    db: Session = Depends(get_db),
) -> DailyCollectionReportOut:
    """Daily verified collections breakdown by mode and branch."""
    return get_daily_collection_report(db, ctx, report_date=report_date, branch_id=branch_id)


@router.get("/company/reports/monthly-collections", response_model=MonthlyCollectionReportOut)
def company_report_monthly(
    year: int = Query(default=2026, ge=2020, le=2100),
    month: int = Query(default=12, ge=1, le=12),
    branch_id: uuid.UUID | None = None,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_COMPANY_REPORTS)),
    db: Session = Depends(get_db),
) -> MonthlyCollectionReportOut:
    """Monthly verified collections with per-day trend and mode mix."""
    return get_monthly_collection_report(db, ctx, year=year, month=month, branch_id=branch_id)


@router.get("/company/reports/outstanding-dues", response_model=MemberOutstandingDuesReportOut)
def company_report_outstanding_dues(
    as_of_date: date = Query(default_factory=date.today),
    branch_id: uuid.UUID | None = None,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_COMPANY_REPORTS)),
    db: Session = Depends(get_db),
) -> MemberOutstandingDuesReportOut:
    """Member-wise unpaid instalment dues up to as_of_date."""
    return get_member_outstanding_dues_report(db, ctx, as_of_date=as_of_date, branch_id=branch_id)


@router.get("/company/reports/scheme-collections", response_model=SchemeCollectionReportOut)
def company_report_scheme_collections(
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_COMPANY_REPORTS)),
    db: Session = Depends(get_db),
) -> SchemeCollectionReportOut:
    """Scheme-wise net collected vs. reversed totals."""
    return get_scheme_collection_report(
        db, ctx, from_date=from_date, to_date=to_date, branch_id=branch_id
    )


@router.get("/company/reports/agent-collections", response_model=AgentCollectionReportOut)
def company_report_agent_collections(
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_COMPANY_REPORTS)),
    db: Session = Depends(get_db),
) -> AgentCollectionReportOut:
    """Agent-wise approved collections, pending cash, handovers, and open discrepancies."""
    return get_agent_collection_report(
        db, ctx, from_date=from_date, to_date=to_date, branch_id=branch_id
    )


@router.get("/company/reports/rejected-reversed", response_model=RejectedReversedReportOut)
def company_report_rejected_reversed(
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_COMPANY_REPORTS)),
    db: Session = Depends(get_db),
) -> RejectedReversedReportOut:
    """Rejected submissions and reversed approved payments register."""
    return get_rejected_reversed_report(
        db, ctx, from_date=from_date, to_date=to_date, branch_id=branch_id
    )


@router.get("/company/reports/receipt-register", response_model=ReceiptRegisterReportOut)
def company_report_receipt_register(
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
    ctx: TenantContext = Depends(require_permission(Permission.VIEW_COMPANY_REPORTS)),
    db: Session = Depends(get_db),
) -> ReceiptRegisterReportOut:
    """Sequential receipt register across active and cancelled receipts."""
    return get_receipt_register_report(
        db, ctx, from_date=from_date, to_date=to_date, branch_id=branch_id
    )


@router.get("/company/reports/export")
def company_export_report(
    request: Request,
    report_type: ReportKind = Query(...),
    export_format: Literal["csv", "pdf"] = Query(default="csv", alias="format"),
    report_date: date | None = None,
    year: int | None = Query(default=None, ge=2020, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    as_of_date: date | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
    ctx: TenantContext = Depends(require_permission(Permission.EXPORT_COMPANY_REPORTS)),
    db: Session = Depends(get_db),
) -> Response:
    """Export any financial report as CSV or tabular PDF (Company Admin only)."""
    ip = request.client.host if request.client else None
    content, filename, media_type = export_report_file(
        db,
        ctx,
        report_type=report_type,
        fmt=export_format,
        report_date=report_date,
        year=year,
        month=month,
        as_of_date=as_of_date,
        from_date=from_date,
        to_date=to_date,
        branch_id=branch_id,
        ip_address=ip,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
