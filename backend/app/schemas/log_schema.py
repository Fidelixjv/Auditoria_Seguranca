"""Schemas de log."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class LogListItem(BaseModel):
    id: int
    timestamp: str
    level: str
    service: str
    host: str
    method: str
    route: str
    status: int
    duration_ms: int
    user_id: str
    client_ip_masked: str
    ip_key: str
    event: str
    trace_id: str
    order_id: str | None = None


class LogListResponse(BaseModel):
    items: list[LogListItem]
    total: int
    page: int
    page_size: int
    pages: int
    has_next: bool
    has_prev: bool


class TimelineItem(BaseModel):
    id: int
    timestamp: str
    level: str
    service: str
    event: str
    method: str
    route: str
    status: int
    duration_ms: int


class OrderSummary(BaseModel):
    order_id: str
    events: int
    completed: bool
    failed: bool
    total_value: float
    first_seen: str | None = None
    last_seen: str | None = None


class LogDetailResponse(BaseModel):
    record: dict[str, Any]
    trace_timeline: list[TimelineItem]
    order_timeline: list[TimelineItem]
    order_summary: OrderSummary | None = None


class FilterOption(BaseModel):
    value: str | int
    count: int


class LogMetaResponse(BaseModel):
    levels: list[FilterOption]
    services: list[FilterOption]
    statuses: list[FilterOption]
    events: list[FilterOption]
    countries: list[FilterOption]
    methods: list[FilterOption]
    routes: list[FilterOption]
    period_start: str | None = None
    period_end: str | None = None
    total_records: int = 0
