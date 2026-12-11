"""Endpoints do dashboard."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.schemas.dashboard_schema import ChartPayload, DashboardSummary
from app.services import dashboard_service

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(
    from_value: str | None = Query(default=None, alias="from"),
    to_value: str | None = Query(default=None, alias="to"),
    service: str | None = Query(default=None),
    level: str | None = Query(default=None),
) -> dict:
    return dashboard_service.get_summary(from_value, to_value, service, level)


@router.get("/charts", response_model=ChartPayload)
def charts(
    from_value: str | None = Query(default=None, alias="from"),
    to_value: str | None = Query(default=None, alias="to"),
    service: str | None = Query(default=None),
    interval: str = Query(default="hour", pattern="^(hour|minute)$"),
) -> dict:
    return dashboard_service.get_charts(from_value, to_value, service, interval)


@router.get("/filters")
def filters() -> dict:
    return dashboard_service.get_filters()
