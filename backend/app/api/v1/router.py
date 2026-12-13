"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    agent,
    approvals,
    auctions,
    auth,
    company,
    directory,
    health,
    member,
    organisations,
    payments,
    reconciliation,
    schemes,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(organisations.router)
api_router.include_router(admin.router)
api_router.include_router(company.router)
api_router.include_router(directory.router)
api_router.include_router(schemes.router)
api_router.include_router(agent.router)
api_router.include_router(member.router)
api_router.include_router(payments.router)
api_router.include_router(approvals.router)
api_router.include_router(reconciliation.router)
api_router.include_router(auctions.router)
