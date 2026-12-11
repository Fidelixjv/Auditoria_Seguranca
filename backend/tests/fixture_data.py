"""Registros determinísticos usados pelos testes do backend."""

from __future__ import annotations

import json


def make_record(
    timestamp: str,
    level: str,
    service: str,
    status: int,
    duration_ms: int,
    client_ip: str,
    user_id: str,
    event: str,
    *,
    route: str = "/fixture",
    method: str = "GET",
    country: str = "BR",
    trace_id: str = "aaaaaaaaaaaaaaaa",
    span_id: str = "1111111111111111",
    order_id: str | None = None,
    order_value: float = 0,
    user_agent: str = "fixture-agent/1.0",
) -> dict:
    return {
        "timestamp": timestamp,
        "level": level,
        "service": service,
        "environment": "production",
        "host": "host-a",
        "trace_id": trace_id,
        "span_id": span_id,
        "client_ip": client_ip,
        "country": country,
        "method": method,
        "route": route,
        "status": status,
        "duration_ms": duration_ms,
        "user_id": user_id,
        "event": event,
        "user_agent": user_agent,
        "dataset_id": "ds-fixture",
        "order_id": order_id,
        "order_value": order_value,
    }


RECORDS = [
    make_record("2026-01-01T10:00:00.1Z", "INFO", "checkout-service", 200, 100, "10.0.0.4", "usr_ana", "checkout_started", route="/checkout/start", method="POST"),
    make_record("2026-01-01T10:00:30.20Z", "INFO", "checkout-service", 201, 120, "10.0.0.4", "usr_ana", "purchase_completed", route="/checkout/complete", method="POST", order_id="ord_1001", order_value=50),
    make_record("2026-01-01T10:01:00.300Z", "WARN", "catalog-api", 400, 50, "10.0.0.1", "usr_mallory", "invalid_request", route="/catalog/search"),
    make_record("2026-01-01T10:01:10.400Z", "WARN", "catalog-api", 401, 40, "10.0.0.1", "usr_bob", "login_failed", route="/auth/login", method="POST"),
    make_record("2026-01-01T10:01:20.500Z", "WARN", "catalog-api", 401, 40, "10.0.0.1", "usr_carol", "login_failed", route="/auth/login", method="POST"),
    make_record("2026-01-01T10:01:30.600Z", "WARN", "catalog-api", 401, 40, "10.0.0.1", "usr_dave", "login_failed", route="/auth/login", method="POST"),
    make_record("2026-01-01T10:01:40.700Z", "WARN", "catalog-api", 429, 30, "10.0.0.1", "usr_erin", "rate_limited", route="/catalog/search"),
    make_record("2026-01-01T10:02:00.800Z", "ERROR", "payment-gateway", 500, 800, "10.0.0.2", "usr_frank", "payment_error", route="/pay", method="POST"),
    make_record("2026-01-01T10:02:10.900Z", "ERROR", "payment-gateway", 503, 900, "10.0.0.2", "usr_frank", "payment_error", route="/pay", method="POST"),
    make_record("2026-01-01T10:02:20.950Z", "WARN", "api-gateway", 403, 20, "10.0.0.2", "usr_grace", "blocked_request", route="/admin"),
    make_record("2026-01-01T10:03:00Z", "WARN", "api-gateway", 403, 20, "10.0.0.3", "usr_heidi", "blocked_request", route="/admin"),
    make_record("2026-01-01T10:04:00Z", "WARN", "inventory-worker", 409, 60, "10.0.0.4", "usr_ivan", "insufficient_stock", route="/stock/reserve", order_id="ord_1002"),
    make_record("2026-01-01T10:05:00Z", "ERROR", "checkout-service", 500, 300, "10.0.0.2", "usr_judy", "checkout_payment_failed", route="/checkout/complete", method="POST", order_id="ord_1003"),
    make_record("2026-01-01T10:05:30Z", "INFO", "catalog-api", 200, 80, "2001:db8::1", "usr_karl", "product_viewed", route="/catalog/product", country="US", user_agent="fixture-ipv6/1.0"),
]

# Somente os dois primeiros registros compartilham o mesmo trace.
for _index, _record in enumerate(RECORDS):
    if _index >= 2:
        _record["trace_id"] = f"trace-{_index:04d}"
        _record["span_id"] = f"span-{_index:04d}"

INVALID_LINES = [
    b'{"broken": ',
    b'{"timestamp": "2026-01-01T10:00:00Z", "level": "INFO"}',
    b'[1, 2, 3]',
]


def serialize(record: dict) -> bytes:
    return json.dumps(record, ensure_ascii=False, sort_keys=True).encode("utf-8")
