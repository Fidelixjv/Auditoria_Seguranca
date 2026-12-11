"""Endpoints de auditoria.

Os limiares podem ser sobrescritos por query string para permitir que a
própria tela de auditoria apresente cenários alternativos sem alterar o
arquivo de configuração.
"""

from __future__ import annotations

import math
from typing import Any

from fastapi import APIRouter, Query

from app.config import AUDIT_DEFAULTS
from app.schemas.dashboard_schema import AuditFindingsResponse, AuditSummary
from app.services import audit_service

router = APIRouter(prefix="/api/audit", tags=["audit"])


def _overrides(
    auth_fail_min: int | None,
    blocked_min: int | None,
    rate_limit_min: int | None,
    burst_min: int | None,
    episode_gap: int | None,
    coordination_window: int | None,
    coordination_min_ips: int | None,
    error_window: int | None,
    error_sigma: float | None,
    error_min_count: int | None,
    payment_min_count: int | None,
    stock_min_count: int | None,
    order_grace: int | None,
) -> dict[str, Any]:
    return {
        "auth_fail_min_episode": auth_fail_min,
        "blocked_min_episode": blocked_min,
        "rate_limit_min_episode": rate_limit_min,
        "burst_min_requests_per_minute": burst_min,
        "episode_gap_minutes": episode_gap,
        "coordination_window_minutes": coordination_window,
        "coordination_min_ips": coordination_min_ips,
        "error_window_minutes": error_window,
        "error_sigma": error_sigma,
        "error_min_count": error_min_count,
        "payment_min_count": payment_min_count,
        "stock_min_count": stock_min_count,
        "order_grace_minutes": order_grace,
    }


@router.get("/summary", response_model=AuditSummary)
def summary(
    from_value: str | None = Query(default=None, alias="from"),
    to_value: str | None = Query(default=None, alias="to"),
    auth_fail_min: int | None = Query(default=None, ge=1),
    blocked_min: int | None = Query(default=None, ge=1),
    rate_limit_min: int | None = Query(default=None, ge=1),
    burst_min: int | None = Query(default=None, ge=1),
    episode_gap: int | None = Query(default=None, ge=1, le=120),
    coordination_window: int | None = Query(default=None, ge=1, le=60),
    coordination_min_ips: int | None = Query(default=None, ge=2, le=50),
    error_window: int | None = Query(default=None, ge=1, le=60),
    error_sigma: float | None = Query(default=None, ge=0, le=10),
    error_min_count: int | None = Query(default=None, ge=1),
    payment_min_count: int | None = Query(default=None, ge=1),
    stock_min_count: int | None = Query(default=None, ge=1),
    order_grace: int | None = Query(default=None, ge=1, le=1440),
) -> dict:
    payload = audit_service.build_audit(
        from_value,
        to_value,
        _overrides(
            auth_fail_min,
            blocked_min,
            rate_limit_min,
            burst_min,
            episode_gap,
            coordination_window,
            coordination_min_ips,
            error_window,
            error_sigma,
            error_min_count,
            payment_min_count,
            stock_min_count,
            order_grace,
        ),
    )
    return {key: value for key, value in payload.items() if key != "findings"}


@router.get("/events", response_model=AuditFindingsResponse)
def events(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    finding_type: str | None = Query(default=None, alias="type"),
    severity: str | None = Query(default=None, pattern="^(high|medium|low|info)$"),
    q: str | None = Query(default=None, max_length=200),
    from_value: str | None = Query(default=None, alias="from"),
    to_value: str | None = Query(default=None, alias="to"),
    auth_fail_min: int | None = Query(default=None, ge=1),
    blocked_min: int | None = Query(default=None, ge=1),
    rate_limit_min: int | None = Query(default=None, ge=1),
    burst_min: int | None = Query(default=None, ge=1),
    episode_gap: int | None = Query(default=None, ge=1, le=120),
    coordination_window: int | None = Query(default=None, ge=1, le=60),
    coordination_min_ips: int | None = Query(default=None, ge=2, le=50),
    error_window: int | None = Query(default=None, ge=1, le=60),
    error_sigma: float | None = Query(default=None, ge=0, le=10),
    error_min_count: int | None = Query(default=None, ge=1),
    payment_min_count: int | None = Query(default=None, ge=1),
    stock_min_count: int | None = Query(default=None, ge=1),
    order_grace: int | None = Query(default=None, ge=1, le=1440),
) -> dict:
    payload = audit_service.build_audit(
        from_value,
        to_value,
        _overrides(
            auth_fail_min,
            blocked_min,
            rate_limit_min,
            burst_min,
            episode_gap,
            coordination_window,
            coordination_min_ips,
            error_window,
            error_sigma,
            error_min_count,
            payment_min_count,
            stock_min_count,
            order_grace,
        ),
    )
    findings = audit_service.filter_findings(payload["findings"], finding_type, severity, q)
    total = len(findings)
    pages = math.ceil(total / page_size) if total else 0
    start = (page - 1) * page_size
    return {
        "items": findings[start : start + page_size],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


@router.get("/rules")
def rules() -> dict:
    return {
        "defaults": {
            key: value for key, value in vars(AUDIT_DEFAULTS).items()
        },
        "descriptions": audit_service.CRITERIA_DESCRIPTIONS,
        "limitations": audit_service.LIMITATIONS,
        "note": (
            "Os limiares podem ser ajustados por variáveis de ambiente no "
            "backend/.env ou pela query string dos endpoints /api/audit/*."
        ),
    }
