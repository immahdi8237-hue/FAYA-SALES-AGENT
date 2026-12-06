"""Aggregate all API routers under a single /api prefix."""
from __future__ import annotations

from fastapi import APIRouter

from app.api import (
    admin,
    agent_tasks,
    auth,
    branding,
    campaigns,
    conversations,
    dashboard,
    invoices,
    marketing,
    notifications,
    operations,
    opportunities,
    pipeline,
    projects,
    sources,
)

api_router = APIRouter()
api_router.include_router(branding.router)
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(opportunities.router)
api_router.include_router(sources.router)
api_router.include_router(conversations.router)
api_router.include_router(campaigns.router)
api_router.include_router(marketing.router)
api_router.include_router(pipeline.router)
api_router.include_router(projects.router)
api_router.include_router(agent_tasks.router)
api_router.include_router(invoices.router)
api_router.include_router(admin.router)
api_router.include_router(operations.router)
api_router.include_router(notifications.router)
