"""Agregações do dashboard principal.

As estatísticas usam as tabelas agregadas (log_minutes, duration_buckets),
que são somas exatas dos registros reais calculadas na importação. Isso evita
varrer 2M de linhas a cada requisição sem introduzir valores fictícios.
"""

from __future__ import annotations

import json
import math
from typing import Any

from sqlalchemy import text

from app.config import DASHBOARD_CACHE_TTL  # noqa: F401 - mantido para configuração
from app.database.connection import engine
from app.utils.cache import dashboard_cache
from app.utils.time_utils import iso_from_ms, parse_bound, utcnow_iso


def _minute_filters(
    from_value: str | None,
    to_value: str | None,
    service: str | None = None,
    level: str | None = None,
) -> tuple[str, dict[str, Any]]:
    clauses = ["1=1"]
    params: dict[str, Any] = {}
    from_ms = parse_bound(from_value)
    to_ms = parse_bound(to_value, end_of_day=True)
    if from_ms is not None:
        clauses.append("minute_ms >= :from_ms")
        params["from_ms"] = from_ms
    if to_ms is not None:
        clauses.append("minute_ms <= :to_ms")
        params["to_ms"] = to_ms
    if service:
        clauses.append("service = :service")
        params["service"] = service
    if level:
        clauses.append("level = :level")
        params["level"] = level.upper()
    return " AND ".join(clauses), params


def _cache_key(name: str, *parts: Any) -> str:
    return f"{name}:{json.dumps(parts, sort_keys=True, ensure_ascii=False)}"


def _p95_from_buckets(
    from_value: str | None, to_value: str | None, service: str | None
) -> dict[str, int]:
    """p95 por serviço a partir do histograma horário de durações.

    O histograma guarda a contagem por valor exato de duration_ms, então o
    percentil é exato dentro das horas incluídas no período.
    """
    clauses = ["1=1"]
    params: dict[str, Any] = {}
    from_ms = parse_bound(from_value)
    to_ms = parse_bound(to_value, end_of_day=True)
    if from_ms is not None:
        clauses.append("hour_bucket >= :h_from")
        params["h_from"] = iso_from_ms(from_ms)[:13]
    if to_ms is not None:
        clauses.append("hour_bucket <= :h_to")
        params["h_to"] = iso_from_ms(to_ms)[:13]
    if service:
        clauses.append("service = :service")
        params["service"] = service

    with engine.connect() as connection:
        rows = connection.execute(
            text(
                f"""
                SELECT service, duration_ms, SUM(count) AS count
                FROM duration_buckets
                WHERE {' AND '.join(clauses)}
                GROUP BY service, duration_ms
                ORDER BY service, duration_ms
                """
            ),
            params,
        ).mappings().all()

    totals: dict[str, int] = {}
    result: dict[str, int] = {}
    for row in rows:
        totals[row["service"]] = totals.get(row["service"], 0) + int(row["count"])

    cumulative: dict[str, int] = {}
    targets = {name: math.ceil(total * 0.95) for name, total in totals.items()}
    for row in rows:
        name = row["service"]
        if name in result:
            continue
        cumulative[name] = cumulative.get(name, 0) + int(row["count"])
        if cumulative[name] >= targets.get(name, 0):
            result[name] = int(row["duration_ms"])
    return result


def _p95(where: str, params: dict[str, Any], total: int) -> int | None:
    if total <= 0:
        return None
    # Nearest-rank consistente com o cálculo do histograma por serviço.
    offset = min(total - 1, max(0, math.ceil(total * 0.95) - 1))
    query = text(
        f"SELECT duration_ms FROM logs WHERE {where} "
        "ORDER BY duration_ms LIMIT 1 OFFSET :offset"
    )
    with engine.connect() as connection:
        value = connection.execute(query, {**params, "offset": offset}).scalar()
    return int(value) if value is not None else None


def get_summary(
    from_value: str | None = None,
    to_value: str | None = None,
    service: str | None = None,
    level: str | None = None,
) -> dict[str, Any]:
    key = _cache_key("summary", from_value, to_value, service, level)
    cached = dashboard_cache.get(key)
    if cached is not None:
        return cached

    clauses = ["1=1"]
    params: dict[str, Any] = {}
    from_ms = parse_bound(from_value)
    to_ms = parse_bound(to_value, end_of_day=True)
    if from_ms is not None:
        clauses.append("ts_epoch_ms >= :from_ms")
        params["from_ms"] = from_ms
    if to_ms is not None:
        clauses.append("ts_epoch_ms <= :to_ms")
        params["to_ms"] = to_ms
    if service:
        clauses.append("service = :service")
        params["service"] = service
    if level:
        clauses.append("level = :level")
        params["level"] = level.upper()
    where = " AND ".join(clauses)

    query = text(
        f"""
        SELECT
            COUNT(*) AS total_records,
            COALESCE(SUM(CASE WHEN level = 'INFO' THEN 1 ELSE 0 END), 0) AS info_count,
            COALESCE(SUM(CASE WHEN level = 'WARN' THEN 1 ELSE 0 END), 0) AS warn_count,
            COALESCE(SUM(CASE WHEN level = 'ERROR' THEN 1 ELSE 0 END), 0) AS error_count,
            COALESCE(SUM(CASE WHEN status >= 400 THEN 1 ELSE 0 END), 0) AS http_errors,
            COALESCE(SUM(CASE WHEN status >= 500 THEN 1 ELSE 0 END), 0) AS server_errors,
            COALESCE(AVG(duration_ms), 0) AS avg_duration_ms,
            MIN(ts_epoch_ms) AS period_start,
            MAX(ts_epoch_ms) AS period_end,
            COUNT(DISTINCT service) AS services_count,
            COUNT(DISTINCT host) AS hosts_count
        FROM logs
        WHERE {where}
        """
    )
    with engine.connect() as connection:
        row = connection.execute(query, params).mappings().one()

    total = int(row["total_records"] or 0)
    http_errors = int(row["http_errors"] or 0)
    result = {
        "total_records": total,
        "total_requests": total,
        "info_count": int(row["info_count"] or 0),
        "warn_count": int(row["warn_count"] or 0),
        "error_count": int(row["error_count"] or 0),
        "http_errors": http_errors,
        "server_errors": int(row["server_errors"] or 0),
        "error_rate": round(http_errors / total * 100, 3) if total else 0.0,
        "avg_duration_ms": round(float(row["avg_duration_ms"] or 0), 2),
        "p95_duration_ms": _p95(where, params, total),
        "services_count": int(row["services_count"] or 0),
        "hosts_count": int(row["hosts_count"] or 0),
        "period_start": iso_from_ms(row["period_start"]),
        "period_end": iso_from_ms(row["period_end"]),
        "has_data": total > 0,
        "generated_at": utcnow_iso(),
    }
    dashboard_cache.set(key, result)
    return result


def get_charts(
    from_value: str | None = None,
    to_value: str | None = None,
    service: str | None = None,
    interval: str = "hour",
) -> dict[str, Any]:
    interval = interval if interval in {"hour", "minute"} else "hour"
    key = _cache_key("charts", from_value, to_value, service, interval)
    cached = dashboard_cache.get(key)
    if cached is not None:
        return cached

    where, params = _minute_filters(from_value, to_value, service)
    bucket_expression = (
        "minute_bucket" if interval == "minute" else "substr(minute_bucket, 1, 13)"
    )

    with engine.connect() as connection:
        period = connection.execute(
            text("SELECT MIN(ts_epoch_ms) AS start, MAX(ts_epoch_ms) AS end FROM logs")
        ).mappings().one()

        level_rows = connection.execute(
            text(
                f"SELECT level, SUM(count) AS count FROM log_minutes "
                f"WHERE {where} GROUP BY level ORDER BY count DESC"
            ),
            params,
        ).mappings().all()

        time_series = connection.execute(
            text(
                f"""
                SELECT {bucket_expression} AS bucket,
                       SUM(count) AS total,
                       SUM(CASE WHEN level = 'INFO' THEN count ELSE 0 END) AS info,
                       SUM(CASE WHEN level = 'WARN' THEN count ELSE 0 END) AS warn,
                       SUM(CASE WHEN level = 'ERROR' THEN count ELSE 0 END) AS error,
                       SUM(CASE WHEN status >= 400 THEN count ELSE 0 END) AS http_errors,
                       SUM(CASE WHEN status >= 500 THEN count ELSE 0 END) AS server_errors
                FROM log_minutes WHERE {where}
                GROUP BY bucket ORDER BY bucket
                """
            ),
            params,
        ).mappings().all()

        services = connection.execute(
            text(
                f"""
                SELECT service,
                       SUM(count) AS count,
                       SUM(CASE WHEN status >= 400 THEN count ELSE 0 END) AS error_count,
                       SUM(CASE WHEN status >= 500 THEN count ELSE 0 END) AS server_errors,
                       SUM(duration_sum) AS duration_sum,
                       MAX(duration_max) AS max_duration_ms
                FROM log_minutes WHERE {where}
                GROUP BY service ORDER BY count DESC
                """
            ),
            params,
        ).mappings().all()

        status_codes = connection.execute(
            text(
                f"SELECT status, SUM(count) AS count FROM log_minutes "
                f"WHERE {where} GROUP BY status ORDER BY count DESC"
            ),
            params,
        ).mappings().all()

    p95_by_service = _p95_from_buckets(from_value, to_value, service)

    service_stats = []
    for row in services:
        count = int(row["count"] or 0)
        error_count = int(row["error_count"] or 0)
        duration_sum = int(row["duration_sum"] or 0)
        service_name = row["service"]
        service_stats.append(
            {
                "service": service_name,
                "count": count,
                "error_count": error_count,
                "server_errors": int(row["server_errors"] or 0),
                "error_rate": round(error_count / count * 100, 3) if count else 0.0,
                "avg_duration_ms": round(duration_sum / count, 2) if count else 0.0,
                "p95_duration_ms": p95_by_service.get(service_name),
                "max_duration_ms": int(row["max_duration_ms"] or 0),
            }
        )

    total = sum(int(row["count"] or 0) for row in level_rows)
    level_payload = [
        {
            "level": row["level"],
            "count": int(row["count"] or 0),
            "percentage": round(int(row["count"] or 0) / total * 100, 2) if total else 0.0,
        }
        for row in level_rows
    ]

    result = {
        "interval": interval,
        "period_start": iso_from_ms(period["start"]),
        "period_end": iso_from_ms(period["end"]),
        "levels": level_payload,
        "time_series": [
            {
                "bucket": row["bucket"],
                "total": int(row["total"] or 0),
                "info": int(row["info"] or 0),
                "warn": int(row["warn"] or 0),
                "error": int(row["error"] or 0),
                "http_errors": int(row["http_errors"] or 0),
                "server_errors": int(row["server_errors"] or 0),
            }
            for row in time_series
        ],
        "services": service_stats,
        "status_codes": [
            {"status": int(row["status"]), "count": int(row["count"] or 0)}
            for row in status_codes
        ],
        "durations": service_stats,
        "generated_at": utcnow_iso(),
    }
    dashboard_cache.set(key, result)
    return result


def get_filters() -> dict[str, Any]:
    key = _cache_key("filters")
    cached = dashboard_cache.get(key)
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
    dashboard_cache.set(key, result)
    return result
