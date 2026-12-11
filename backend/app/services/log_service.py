"""Consultas e detalhes da página de logs."""

from __future__ import annotations

import json
import math
import re
from typing import Any

from sqlalchemy import text

from app.database.connection import engine
from app.utils.cache import logs_cache
from app.utils.time_utils import iso_from_ms, parse_bound

LIST_FIELDS = """
    id, timestamp_iso, level, service, host, method, route, status,
    duration_ms, user_id, client_ip_masked, ip_key, event, trace_id, order_id
"""

DETAIL_COLUMNS = """
    id, timestamp_iso, level, service, environment, host, trace_id, span_id,
    parent_span_id, client_ip_masked, ip_key, country, method, route, status,
    duration_ms, user_id, event, order_value, order_id, user_agent, dataset_id
"""

SORT_COLUMNS = {
    "timestamp": "ts_epoch_ms",
    "duration": "duration_ms",
    "status": "status",
}

IPV4_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
USER_RE = re.compile(r"^usr_[A-Za-z0-9_]+$")
ORDER_RE = re.compile(r"^ord_[A-Za-z0-9_]+$")
HASH_RE = re.compile(r"^[0-9a-fA-F]{12,64}$")

SEARCH_COLUMNS = (
    "route",
    "event",
    "user_id",
    "trace_id",
    "order_id",
    "user_agent",
    "client_ip_masked",
    "host",
    "method",
)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_where(
    q: str | None,
    level: str | None,
    service: str | None,
    status: str | None,
    event: str | None,
    country: str | None,
    method: str | None,
    ip_key: str | None,
    from_value: str | None,
    to_value: str | None,
) -> tuple[str, dict[str, Any]]:
    clauses = ["1=1"]
    params: dict[str, Any] = {}

    if q and q.strip():
        term = q.strip()
        if USER_RE.match(term) or term == "anonymous":
            clauses.append("user_id = :q_user")
            params["q_user"] = term
        elif ORDER_RE.match(term):
            clauses.append("order_id = :q_order")
            params["q_order"] = term
        elif HASH_RE.match(term):
            clauses.append("(trace_id = :q_hash OR span_id = :q_hash)")
            params["q_hash"] = term
        elif IPV4_RE.match(term):
            clauses.append("(client_ip = :q_ip OR ip_key = :q_ip)")
            params["q_ip"] = term
        else:
            pattern = f"%{_escape_like(term.lower())}%"
            search = " OR ".join(
                f"LOWER({column}) LIKE :q_pattern ESCAPE '\\'"
                for column in SEARCH_COLUMNS
            )
            clauses.append(f"({search})")
            params["q_pattern"] = pattern

    for column, value in (
        ("level", level.upper() if level else None),
        ("service", service),
        ("event", event),
        ("country", country),
        ("method", method.upper() if method else None),
        ("ip_key", ip_key),
    ):
        if value:
            clauses.append(f"{column} = :{column}")
            params[column] = value

    if status:
        try:
            status_values = [int(item) for item in status.split(",") if item.strip()]
        except ValueError:
            status_values = []
        if status_values:
            placeholders = ", ".join(f":status_{index}" for index in range(len(status_values)))
            clauses.append(f"status IN ({placeholders})")
            for index, value in enumerate(status_values):
                params[f"status_{index}"] = value

    from_ms = parse_bound(from_value)
    to_ms = parse_bound(to_value, end_of_day=True)
    if from_ms is not None:
        clauses.append("ts_epoch_ms >= :from_ms")
        params["from_ms"] = from_ms
    if to_ms is not None:
        clauses.append("ts_epoch_ms <= :to_ms")
        params["to_ms"] = to_ms

    return " AND ".join(clauses), params


def _cache_key(prefix: str, *parts: Any) -> str:
    return f"{prefix}:{json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)}"


def get_logs(
    page: int = 1,
    page_size: int = 50,
    q: str | None = None,
    level: str | None = None,
    service: str | None = None,
    status: str | None = None,
    event: str | None = None,
    country: str | None = None,
    method: str | None = None,
    ip_key: str | None = None,
    from_value: str | None = None,
    to_value: str | None = None,
    sort: str = "timestamp",
    order: str = "desc",
) -> dict[str, Any]:
    page = max(1, int(page))
    page_size = max(1, min(200, int(page_size)))
    sort_column = SORT_COLUMNS.get(sort, "ts_epoch_ms")
    direction = "ASC" if str(order).lower() == "asc" else "DESC"

    where, params = _build_where(
        q, level, service, status, event, country, method, ip_key, from_value, to_value
    )
    filter_key = _cache_key(
        "count", where, params
    )
    total = logs_cache.get(filter_key)
    if total is None:
        with engine.connect() as connection:
            total = int(
                connection.execute(
                    text(f"SELECT COUNT(*) FROM logs WHERE {where}"), params
                ).scalar()
                or 0
            )
        logs_cache.set(filter_key, total)

    offset = (page - 1) * page_size
    query = text(
        f"""
        SELECT {LIST_FIELDS}
        FROM logs
        WHERE {where}
        ORDER BY {sort_column} {direction}, id {direction}
        LIMIT :limit OFFSET :offset
        """
    )
    with engine.connect() as connection:
        rows = connection.execute(
            query, {**params, "limit": page_size, "offset": offset}
        ).mappings().all()

    items = [
        {
            "id": int(row["id"]),
            "timestamp": row["timestamp_iso"],
            "level": row["level"],
            "service": row["service"],
            "host": row["host"],
            "method": row["method"],
            "route": row["route"],
            "status": int(row["status"]),
            "duration_ms": int(row["duration_ms"]),
            "user_id": row["user_id"],
            "client_ip_masked": row["client_ip_masked"],
            "ip_key": row["ip_key"],
            "event": row["event"],
            "trace_id": row["trace_id"],
            "order_id": row["order_id"],
        }
        for row in rows
    ]
    pages = math.ceil(total / page_size) if total else 0
    return {
        "items": items,
        "total": int(total),
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "has_next": page < pages,
        "has_prev": page > 1,
    }


def _timeline(where: str, params: dict[str, Any], limit: int = 50) -> list[dict[str, Any]]:
    query = text(
        f"""
        SELECT id, timestamp_iso, level, service, event, method, route,
               status, duration_ms
        FROM logs WHERE {where}
        ORDER BY ts_epoch_ms ASC, id ASC LIMIT :limit
        """
    )
    with engine.connect() as connection:
        rows = connection.execute(query, {**params, "limit": limit}).mappings().all()
    return [
        {
            "id": int(row["id"]),
            "timestamp": row["timestamp_iso"],
            "level": row["level"],
            "service": row["service"],
            "event": row["event"],
            "method": row["method"],
            "route": row["route"],
            "status": int(row["status"]),
            "duration_ms": int(row["duration_ms"]),
        }
        for row in rows
    ]


def get_log_detail(log_id: int) -> dict[str, Any] | None:
    with engine.connect() as connection:
        row = connection.execute(
            text(f"SELECT {DETAIL_COLUMNS} FROM logs WHERE id = :log_id"),
            {"log_id": log_id},
        ).mappings().first()
    if row is None:
        return None

    record = {
        "id": int(row["id"]),
        "timestamp": row["timestamp_iso"],
        "level": row["level"],
        "service": row["service"],
        "environment": row["environment"],
        "host": row["host"],
        "trace_id": row["trace_id"],
        "span_id": row["span_id"],
        "parent_span_id": row["parent_span_id"],
        "client_ip_masked": row["client_ip_masked"],
        "ip_key": row["ip_key"],
        "country": row["country"],
        "method": row["method"],
        "route": row["route"],
        "status": int(row["status"]),
        "duration_ms": int(row["duration_ms"]),
        "user_id": row["user_id"],
        "event": row["event"],
        "order_value": float(row["order_value"] or 0),
        "order_id": row["order_id"],
        "user_agent": row["user_agent"],
        "dataset_id": row["dataset_id"],
    }

    trace_timeline = _timeline("trace_id = :trace_id", {"trace_id": row["trace_id"]})
    order_timeline: list[dict[str, Any]] = []
    order_summary = None
    if row["order_id"]:
        order_timeline = _timeline(
            "order_id = :order_id", {"order_id": row["order_id"]}
        )
        events = [item["event"] for item in order_timeline]
        total_value = 0.0
        if order_timeline:
            with engine.connect() as connection:
                total_value = float(
                    connection.execute(
                        text(
                            "SELECT COALESCE(SUM(order_value), 0) FROM logs "
                            "WHERE order_id = :order_id"
                        ),
                        {"order_id": row["order_id"]},
                    ).scalar()
                    or 0
                )
        order_summary = {
            "order_id": row["order_id"],
            "events": len(order_timeline),
            "completed": "purchase_completed" in events,
            "failed": bool(
                {"checkout_payment_failed", "checkout_rejected"}.intersection(events)
            ),
            "total_value": round(total_value, 2),
            "first_seen": order_timeline[0]["timestamp"] if order_timeline else None,
            "last_seen": order_timeline[-1]["timestamp"] if order_timeline else None,
        }

    return {
        "record": record,
        "trace_timeline": trace_timeline,
        "order_timeline": order_timeline,
        "order_summary": order_summary,
    }


def get_meta() -> dict[str, Any]:
    key = _cache_key("meta")
    cached = logs_cache.get(key)
    if cached is not None:
        return cached

    result: dict[str, Any] = {}
    with engine.connect() as connection:
        for response_key, column in (
            ("levels", "level"),
            ("services", "service"),
            ("statuses", "status"),
        ):
            rows = connection.execute(
                text(
                    f"SELECT {column} AS value, SUM(count) AS count FROM log_minutes "
                    f"GROUP BY {column} ORDER BY count DESC"
                )
            ).mappings().all()
            result[response_key] = [
                {"value": row["value"], "count": int(row["count"] or 0)}
                for row in rows
            ]

        rows = connection.execute(
            text(
                "SELECT event AS value, SUM(count) AS count FROM event_minutes "
                "GROUP BY event ORDER BY count DESC"
            )
        ).mappings().all()
        result["events"] = [
            {"value": row["value"], "count": int(row["count"] or 0)} for row in rows
        ]

        for response_key, dimension in (
            ("countries", "country"),
            ("methods", "method"),
            ("routes", "route"),
        ):
            rows = connection.execute(
                text(
                    "SELECT value, count FROM dimension_counts "
                    "WHERE dimension = :dimension ORDER BY count DESC LIMIT 100"
                ),
                {"dimension": dimension},
            ).mappings().all()
            result[response_key] = [
                {"value": row["value"], "count": int(row["count"] or 0)}
                for row in rows
            ]

        period = connection.execute(
            text("SELECT MIN(ts_epoch_ms) AS start, MAX(ts_epoch_ms) AS end FROM logs")
        ).mappings().one()
        total = connection.execute(
            text("SELECT COALESCE(SUM(count), 0) FROM log_minutes")
        ).scalar()

    result["period_start"] = iso_from_ms(period["start"])
    result["period_end"] = iso_from_ms(period["end"])
    result["total_records"] = int(total or 0)
    logs_cache.set(key, result)
    return result
