"""Schemas do dashboard, auditoria e importação."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class DashboardSummary(BaseModel):
    total_records: int
    total_requests: int
    info_count: int
    warn_count: int
    error_count: int
    http_errors: int
    server_errors: int
    error_rate: float
    avg_duration_ms: float
    p95_duration_ms: int | None = None
    services_count: int
    hosts_count: int
    period_start: str | None = None
    period_end: str | None = None
    has_data: bool = True
    generated_at: str


class TimePoint(BaseModel):
    bucket: str
    total: int = 0
    info: int = 0
    warn: int = 0
    error: int = 0
    http_errors: int = 0
    server_errors: int = 0


class ServiceStat(BaseModel):
    service: str
    count: int
    error_count: int
    server_errors: int
    error_rate: float
    avg_duration_ms: float
    p95_duration_ms: int | None = None
    max_duration_ms: int


class ChartPayload(BaseModel):
    interval: str
    period_start: str | None = None
    period_end: str | None = None
    levels: list[dict[str, Any]]
    time_series: list[TimePoint]
    services: list[ServiceStat]
    status_codes: list[dict[str, Any]]
    durations: list[ServiceStat]
    generated_at: str


class AuditFinding(BaseModel):
    id: str
    type: str
    types: list[str] = []
    severity: str
    title: str
    first_seen: str
    last_seen: str
    services: list[str]
    countries: list[str]
    user_agents: list[str]
    routes: list[str]
    ips: list[dict[str, Any]]
    ip_count: int = 0
    user_count: int
    sample_users: list[str]
    event_count: int
    signals: list[dict[str, Any]]
    justification: str
    recommendation: str
    related_log_ids: list[int]


class AuditFindingsResponse(BaseModel):
    items: list[AuditFinding]
    total: int
    page: int
    page_size: int
    pages: int


class AuditSummary(BaseModel):
    total_findings: int
    by_severity: dict[str, int]
    by_type: dict[str, int]
    suspicious_ips: int
    auth_failures: int
    blocked_requests: int
    rate_limited: int
    payment_peaks: int
    period_start: str | None = None
    period_end: str | None = None
    timeline: list[dict[str, Any]]
    top_ips: list[dict[str, Any]]
    signals: dict[str, int]
    criteria: dict[str, Any]
    limitations: list[str]
    generated_at: str


class ImportStatus(BaseModel):
    id: int | None = None
    file_name: str | None = None
    status: str = "idle"
    stage: str = "aguardando"
    progress_percent: float = 0.0
    processed_bytes: int = 0
    total_bytes: int = 0
    read_count: int = 0
    imported_count: int = 0
    ignored_count: int = 0
    invalid_count: int = 0
    records_per_second: float = 0.0
    eta_seconds: int | None = None
    started_at: str | None = None
    finished_at: str | None = None
    duration_seconds: float | None = None
    error_message: str | None = None
    invalid_samples: list[dict[str, Any]] = []
    logs_in_database: int = 0


class ImportStartResponse(BaseModel):
    started: bool
    reason: str | None = None
    job: ImportStatus
