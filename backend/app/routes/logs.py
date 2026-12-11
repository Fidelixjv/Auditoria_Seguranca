"""Endpoints de consulta de logs."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas.log_schema import LogDetailResponse, LogListResponse, LogMetaResponse
from app.services import log_service

router = APIRouter(prefix="/api/logs", tags=["logs"])


@router.get("", response_model=LogListResponse)
def list_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    q: str | None = Query(default=None, max_length=200),
    level: str | None = Query(default=None),
    service: str | None = Query(default=None),
    status: str | None = Query(default=None),
    event: str | None = Query(default=None),
    country: str | None = Query(default=None),
    method: str | None = Query(default=None),
    ip_key: str | None = Query(default=None, max_length=32),
    from_value: str | None = Query(default=None, alias="from"),
    to_value: str | None = Query(default=None, alias="to"),
    sort: str = Query(default="timestamp", pattern="^(timestamp|duration|status)$"),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
) -> dict:
    try:
        return log_service.get_logs(
            page=page,
            page_size=page_size,
            q=q,
            level=level,
            service=service,
            status=status,
            event=event,
            country=country,
            method=method,
            ip_key=ip_key,
            from_value=from_value,
            to_value=to_value,
            sort=sort,
            order=order,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/meta", response_model=LogMetaResponse)
def meta() -> dict:
    return log_service.get_meta()


@router.get("/{log_id}", response_model=LogDetailResponse)
def detail(log_id: int) -> dict:
    result = log_service.get_log_detail(log_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Registro não encontrado")
    return result
