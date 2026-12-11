"""Motor de detecção de eventos suspeitos.

Princípios:
- a saída é sempre investigativa: "evento suspeito" / "merece investigação";
  nunca rotula automaticamente algo como ataque ou fraude;
- todos os números vêm do banco importado, sem valores fictícios;
- IPs completos não saem do banco: a API devolve IP mascarado + ip_key;
- critérios são configuráveis por .env e por query string.
"""

from __future__ import annotations

import json
import math
import statistics
from collections import Counter, defaultdict
from typing import Any

from sqlalchemy import text

from app.config import AUDIT_CACHE_TTL, AUDIT_DEFAULTS
from app.database.connection import engine
from app.utils.cache import audit_cache
from app.utils.privacy import ip_key, mask_ip
from app.utils.time_utils import iso_from_ms, parse_bound, utcnow_iso

LIMITATIONS = [
    "O arquivo é um dataset sintético/simulado; os IPs pertencem a faixas de "
    "documentação (RFC 5737) e não representam origens reais.",
    "O campo 'country' é fornecido pelo arquivo, não é geolocalização real.",
    "A janela cobre apenas ~55 horas; baselines sazonais robustos exigiriam "
    "histórico mais longo.",
    "O nível (INFO/WARN/ERROR) é derivado da classe HTTP, não é uma "
    "severidade independente da aplicação.",
    "Não há corpo de requisição, headers, sessão, credenciais ou trilha "
    "administrativa; a análise é heurística.",
    "Um pedido truncado no fim do arquivo é excluído das regras de integridade "
    "por carência de tempo.",
]

CRITERIA_DESCRIPTIONS = {
    "credential_abuse": "Falhas de autenticação (HTTP 401) concentradas em um "
    "mesmo IP durante um episódio.",
    "blocked_scan": "Requisições bloqueadas pelo WAF (HTTP 403), possível "
    "varredura ou tentativa de exploração.",
    "rate_limit_abuse": "Respostas de limitação de taxa (HTTP 429) "
    "concentradas em um IP.",
    "request_burst": "Volume de requisições por minuto acima do padrão "
    "observado nos IPs regulares.",
    "coordinated_activity": "IPs distintos com sinais simultâneos na mesma "
    "janela, sugerindo campanha coordenada.",
    "payment_failure_peak": "Pico relativo de falhas de pagamento em janela "
    "de 5 minutos.",
    "service_error_peak": "Pico relativo de erros 5xx em um serviço.",
    "stock_order_failure": "Concentração de rejeições por estoque insuficiente.",
    "order_integrity": "Pedido com pagamento autorizado e sem conclusão após "
    "o período de carência.",
}

SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2, "info": 3}


def _cache_key(name: str, *parts: Any) -> str:
    return f"{name}:{json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)}"


def resolve_criteria(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    criteria = {
        "auth_fail_min_episode": AUDIT_DEFAULTS.auth_fail_min_episode,
        "blocked_min_episode": AUDIT_DEFAULTS.blocked_min_episode,
        "rate_limit_min_episode": AUDIT_DEFAULTS.rate_limit_min_episode,
        "burst_min_requests_per_minute": AUDIT_DEFAULTS.burst_min_requests_per_minute,
        "episode_gap_minutes": AUDIT_DEFAULTS.episode_gap_minutes,
        "coordination_window_minutes": AUDIT_DEFAULTS.coordination_window_minutes,
        "coordination_min_ips": AUDIT_DEFAULTS.coordination_min_ips,
        "error_window_minutes": AUDIT_DEFAULTS.error_window_minutes,
        "error_sigma": AUDIT_DEFAULTS.error_sigma,
        "error_min_count": AUDIT_DEFAULTS.error_min_count,
        "payment_min_count": AUDIT_DEFAULTS.payment_min_count,
        "stock_min_count": AUDIT_DEFAULTS.stock_min_count,
        "order_grace_minutes": AUDIT_DEFAULTS.order_grace_minutes,
    }
    for key, value in (overrides or {}).items():
        if value is None:
            continue
        if key in criteria:
            criteria[key] = value
    # Saneamento para evitar valores absurdos.
    criteria["episode_gap_minutes"] = max(1, min(120, int(criteria["episode_gap_minutes"])))
    criteria["coordination_window_minutes"] = max(
        1, min(60, int(criteria["coordination_window_minutes"]))
    )
    criteria["coordination_min_ips"] = max(2, min(50, int(criteria["coordination_min_ips"])))
    criteria["error_window_minutes"] = max(1, min(60, int(criteria["error_window_minutes"])))
    criteria["error_sigma"] = max(0.0, min(10.0, float(criteria["error_sigma"])))
    return criteria


def _period_where(from_value: str | None, to_value: str | None) -> tuple[str, dict[str, Any]]:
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
    return " AND ".join(clauses), params


def _period_where_minute(
    from_value: str | None, to_value: str | None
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
    return " AND ".join(clauses), params


def _candidate_ips(
    from_value: str | None,
    to_value: str | None,
    criteria: dict[str, Any],
) -> list[str]:
    """IPs que merecem análise: 4xx suspeitos ou volume por minuto elevado.

    Usa a tabela ip_minutes (agregado real por IP/minuto), evitando varrer
    os 2M de registros.
    """
    minute_where, minute_params = _period_where_minute(from_value, to_value)
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                f"""
                SELECT client_ip
                FROM ip_minutes
                WHERE {minute_where}
                GROUP BY client_ip
                HAVING SUM(auth_failures) >= :auth_min
                    OR SUM(blocked_requests) >= :blocked_min
                    OR SUM(rate_limited) >= :rate_min
                    OR MAX(total) >= :burst_min
                """
            ),
            {
                **minute_params,
                "auth_min": criteria["auth_fail_min_episode"],
                "blocked_min": criteria["blocked_min_episode"],
                "rate_min": criteria["rate_limit_min_episode"],
                "burst_min": criteria["burst_min_requests_per_minute"],
            },
        ).scalars().all()
    return sorted(set(rows))


def _load_ip_rows(
    ips: list[str], where: str, params: dict[str, Any]
) -> list[dict[str, Any]]:
    if not ips:
        return []
    placeholders = ", ".join(f":ip_{index}" for index in range(len(ips)))
    ip_params = {f"ip_{index}": ip for index, ip in enumerate(ips)}
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                f"""
                SELECT id, client_ip, ts_epoch_ms, timestamp_iso, status, level,
                       service, country, user_id, user_agent, route, event
                FROM logs
                WHERE {where} AND client_ip IN ({placeholders})
                ORDER BY client_ip, ts_epoch_ms, id
                """
            ),
            {**params, **ip_params},
        ).mappings().all()
    return [dict(row) for row in rows]


def _sample_ids(rows: list[dict[str, Any]], maximum: int = 8) -> list[int]:
    if not rows:
        return []
    if len(rows) <= maximum:
        return [int(row["id"]) for row in rows]
    step = max(1, len(rows) // maximum)
    sample = [int(rows[index]["id"]) for index in range(0, len(rows), step)]
    return sample[:maximum]


def _build_episodes(
    ip: str, rows: list[dict[str, Any]], criteria: dict[str, Any]
) -> list[dict[str, Any]]:
    gap_ms = int(criteria["episode_gap_minutes"]) * 60_000
    by_minute: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_minute[int(row["ts_epoch_ms"]) // 60_000 * 60_000].append(row)

    minutes = sorted(by_minute)
    if not minutes:
        return []

    groups: list[list[int]] = [[minutes[0]]]
    for minute in minutes[1:]:
        if minute - groups[-1][-1] <= gap_ms:
            groups[-1].append(minute)
        else:
            groups.append([minute])

    episodes: list[dict[str, Any]] = []
    for group in groups:
        episode_rows: list[dict[str, Any]] = []
        for minute in group:
            episode_rows.extend(by_minute[minute])
        if not episode_rows:
            continue

        auth = sum(1 for row in episode_rows if int(row["status"]) == 401)
        blocked = sum(1 for row in episode_rows if int(row["status"]) == 403)
        rate = sum(1 for row in episode_rows if int(row["status"]) == 429)
        max_per_minute = max(len(by_minute[minute]) for minute in group)

        qualifies = (
            auth >= criteria["auth_fail_min_episode"]
            or blocked >= criteria["blocked_min_episode"]
            or rate >= criteria["rate_limit_min_episode"]
            or max_per_minute >= criteria["burst_min_requests_per_minute"]
        )
        if not qualifies:
            continue

        users = {row["user_id"] for row in episode_rows}
        episodes.append(
            {
                "ip": ip,
                "start_ms": int(episode_rows[0]["ts_epoch_ms"]),
                "end_ms": int(episode_rows[-1]["ts_epoch_ms"]),
                "rows": episode_rows,
                "event_count": len(episode_rows),
                "auth_failures": auth,
                "blocked_requests": blocked,
                "rate_limited": rate,
                "max_requests_per_minute": max_per_minute,
                "user_count": len(users),
                "services": Counter(row["service"] for row in episode_rows),
                "countries": Counter(row["country"] for row in episode_rows),
                "user_agents": Counter(row["user_agent"] for row in episode_rows),
                "routes": Counter(row["route"] for row in episode_rows),
                "levels": Counter(row["level"] for row in episode_rows),
            }
        )
    return episodes


def _severity_for_episode(episode: dict[str, Any]) -> str:
    if episode["auth_failures"] >= 5_000 or episode["blocked_requests"] >= 5_000:
        return "high"
    if (
        episode["auth_failures"] >= 500
        or episode["blocked_requests"] >= 500
        or episode["max_requests_per_minute"] >= 100
    ):
        return "high"
    if (
        episode["auth_failures"] >= 100
        or episode["blocked_requests"] >= 50
        or episode["rate_limited"] >= 50
    ):
        return "medium"
    return "low"


def _top(counter: Counter, limit: int = 3) -> list[str]:
    return [value for value, _count in counter.most_common(limit)]


def _ip_payload(episode: dict[str, Any]) -> dict[str, Any]:
    return {
        "ip_masked": mask_ip(episode["ip"]),
        "ip_key": ip_key(episode["ip"]),
        "country": _top(episode["countries"], 1)[0] if episode["countries"] else None,
        "event_count": episode["event_count"],
        "auth_failures": episode["auth_failures"],
        "blocked_requests": episode["blocked_requests"],
        "rate_limited": episode["rate_limited"],
        "max_requests_per_minute": episode["max_requests_per_minute"],
        "user_count": episode["user_count"],
        "user_agents": _top(episode["user_agents"], 3),
        "routes": _top(episode["routes"], 3),
        "first_seen": iso_from_ms(episode["start_ms"]),
        "last_seen": iso_from_ms(episode["end_ms"]),
        "related_log_ids": _sample_ids(episode["rows"], 4),
    }


def _episode_signals(episode: dict[str, Any], criteria: dict[str, Any]) -> list[dict[str, Any]]:
    signals = []
    if episode["auth_failures"] >= criteria["auth_fail_min_episode"]:
        signals.append(
            {
                "type": "credential_abuse",
                "count": episode["auth_failures"],
                "description": (
                    f"{episode['auth_failures']:,} falhas de autenticação (HTTP 401) "
                    f"em {episode['user_count']:,} usuários distintos"
                ),
            }
        )
    if episode["blocked_requests"] >= criteria["blocked_min_episode"]:
        signals.append(
            {
                "type": "blocked_scan",
                "count": episode["blocked_requests"],
                "description": (
                    f"{episode['blocked_requests']:,} requisições bloqueadas pelo WAF "
                    "(HTTP 403) em rotas de possível varredura"
                ),
            }
        )
    if episode["rate_limited"] >= criteria["rate_limit_min_episode"]:
        signals.append(
            {
                "type": "rate_limit_abuse",
                "count": episode["rate_limited"],
                "description": (
                    f"{episode['rate_limited']:,} respostas de limitação de taxa (HTTP 429)"
                ),
            }
        )
    if episode["max_requests_per_minute"] >= criteria["burst_min_requests_per_minute"]:
        signals.append(
            {
                "type": "request_burst",
                "count": episode["max_requests_per_minute"],
                "description": (
                    f"pico de {episode['max_requests_per_minute']:,} requisições em um minuto"
                ),
            }
        )
    return signals


def _campaign_finding(
    episodes: list[dict[str, Any]], index: int, criteria: dict[str, Any]
) -> dict[str, Any]:
    episodes = sorted(episodes, key=lambda episode: episode["start_ms"])
    start_ms = min(episode["start_ms"] for episode in episodes)
    end_ms = max(episode["end_ms"] for episode in episodes)
    total_events = sum(episode["event_count"] for episode in episodes)
    total_auth = sum(episode["auth_failures"] for episode in episodes)
    total_blocked = sum(episode["blocked_requests"] for episode in episodes)
    total_rate = sum(episode["rate_limited"] for episode in episodes)

    services: Counter = Counter()
    countries: Counter = Counter()
    user_agents: Counter = Counter()
    routes: Counter = Counter()
    users: set[str] = set()
    related: list[int] = []
    for episode in episodes:
        services.update(episode["services"])
        countries.update(episode["countries"])
        user_agents.update(episode["user_agents"])
        routes.update(episode["routes"])
        users.update(row["user_id"] for row in episode["rows"])
        related.extend(_sample_ids(episode["rows"], 3))

    signals = [
        {
            "type": "credential_abuse",
            "count": total_auth,
            "description": f"{total_auth:,} falhas de autenticação (HTTP 401) na campanha",
        },
        {
            "type": "blocked_scan",
            "count": total_blocked,
            "description": f"{total_blocked:,} bloqueios do WAF (HTTP 403) na campanha",
        },
        {
            "type": "rate_limit_abuse",
            "count": total_rate,
            "description": f"{total_rate:,} limitações de taxa (HTTP 429) na campanha",
        },
    ]
    signals = [signal for signal in signals if signal["count"] > 0]
    types = ["coordinated_activity"] + [signal["type"] for signal in signals]

    distinct_ips = {episode["ip"] for episode in episodes}
    coordinated = len(distinct_ips) >= criteria["coordination_min_ips"]
    severity = "high" if coordinated else max(
        (_severity_for_episode(episode) for episode in episodes),
        key=lambda value: SEVERITY_RANK.get(value, 3),
    )

    if coordinated:
        title = (
            f"Campanha coordenada: {len(distinct_ips)} IPs com sinais simultâneos "
            f"({total_auth:,} falhas de autenticação, {total_blocked:,} bloqueios WAF)"
        )
    elif total_auth:
        title = f"Falhas de autenticação concentradas em {mask_ip(episodes[0]['ip'])}"
    elif total_blocked:
        title = f"Bloqueios de WAF concentrados em {mask_ip(episodes[0]['ip'])}"
    else:
        title = f"Volume elevado de requisições de {mask_ip(episodes[0]['ip'])}"

    parts = [
        f"Entre {iso_from_ms(start_ms)} e {iso_from_ms(end_ms)} (UTC), "
        f"{len(distinct_ips)} IP(s) geraram {total_events:,} registros"
    ]
    if total_auth:
        parts.append(f"{total_auth:,} falhas de autenticação (401)")
    if total_blocked:
        parts.append(f"{total_blocked:,} bloqueios de WAF (403)")
    if total_rate:
        parts.append(f"{total_rate:,} limitações de taxa (429)")
    parts.append(
        f"pico de {max(episode['max_requests_per_minute'] for episode in episodes):,} "
        "requisições em um único minuto"
    )
    justification = (
        ", ".join(parts)
        + ". Esse padrão é um evento suspeito que merece investigação. "
        "A classificação é heurística e não afirma que houve ataque ou fraude."
    )

    sample_users = sorted(users)[:8]
    recommendation = (
        "Revisar os registros relacionados, confirmar se os IPs pertencem a "
        "parceiros ou testes autorizados, aplicar/validar bloqueio no WAF e "
        "verificar se houve acesso bem-sucedido após as falhas."
    )

    return {
        "id": f"campaign-{index:04d}-{start_ms}",
        "type": "coordinated_activity" if coordinated else types[1],
        "types": types,
        "severity": severity,
        "title": title,
        "first_seen": iso_from_ms(start_ms),
        "last_seen": iso_from_ms(end_ms),
        "services": _top(services, 6),
        "countries": _top(countries, 6),
        "user_agents": _top(user_agents, 6),
        "routes": _top(routes, 6),
        "ips": [_ip_payload(episode) for episode in episodes],
        "ip_count": len(distinct_ips),
        "user_count": len(users),
        "sample_users": sample_users,
        "event_count": total_events,
        "signals": signals,
        "justification": justification,
        "recommendation": recommendation,
        "related_log_ids": related[:16],
    }


def _campaigns(
    episodes: list[dict[str, Any]], criteria: dict[str, Any]
) -> list[dict[str, Any]]:
    if not episodes:
        return []
    episodes = sorted(episodes, key=lambda episode: (episode["start_ms"], episode["end_ms"]))
    window_ms = int(criteria["coordination_window_minutes"]) * 60_000
    groups: list[list[dict[str, Any]]] = []
    for episode in episodes:
        placed = False
        for group in groups:
            group_start = min(item["start_ms"] for item in group)
            group_end = max(item["end_ms"] for item in group)
            if episode["start_ms"] <= group_end + window_ms and episode["end_ms"] >= group_start - window_ms:
                # Evita dois episódios do mesmo IP na mesma campanha.
                if any(item["ip"] == episode["ip"] for item in group):
                    continue
                group.append(episode)
                placed = True
                break
        if not placed:
            groups.append([episode])

    findings = [
        _campaign_finding(group, index, criteria)
        for index, group in enumerate(sorted(groups, key=lambda group: group[0]["start_ms"]))
    ]
    return findings


def _window_series(
    specs: list[tuple[str, str, dict[str, Any]]], window_ms: int
) -> dict[int, int]:
    """Soma contagens agregadas por janela a partir de uma ou mais fontes."""
    series: dict[int, int] = defaultdict(int)
    with engine.connect() as connection:
        for table, clause, params in specs:
            rows = connection.execute(
                text(
                    f"SELECT (minute_ms / :window_ms) AS window_index, "
                    f"SUM(count) AS count FROM {table} "
                    f"WHERE {clause} GROUP BY window_index"
                ),
                {**params, "window_ms": window_ms},
            ).mappings().all()
            for row in rows:
                series[int(row["window_index"])] = series.get(
                    int(row["window_index"]), 0
                ) + int(row["count"] or 0)
    return dict(series)


def _window_peaks(
    series: dict[int, int],
    window_minutes: int,
    sigma: float,
    min_count: int,
) -> list[dict[str, Any]]:
    if not series:
        return []
    window_ms = window_minutes * 60_000
    counts = list(series.values())
    mean = statistics.fmean(counts)
    std = statistics.pstdev(counts) if len(counts) > 1 else 0.0
    threshold = max(float(min_count), mean + sigma * std)

    elevated = [
        (window_index, count)
        for window_index, count in sorted(series.items())
        if count >= threshold
    ]
    if not elevated:
        return []

    groups: list[list[tuple[int, int]]] = [[elevated[0]]]
    for item in elevated[1:]:
        previous_end = groups[-1][-1][0] * window_ms + window_ms
        if item[0] * window_ms - previous_end <= 15 * 60_000:
            groups[-1].append(item)
        else:
            groups.append([item])

    peaks = []
    for group in groups:
        start_ms = group[0][0] * window_ms
        end_ms = (group[-1][0] + 1) * window_ms - 1
        peaks.append(
            {
                "start_ms": start_ms,
                "end_ms": end_ms,
                "count": sum(count for _index, count in group),
                "peak": max(count for _index, count in group),
                "windows": len(group),
                "threshold": round(threshold, 1),
                "baseline": round(mean, 2),
                "stddev": round(std, 2),
                "window_ms": window_ms,
            }
        )
    return peaks


def _operational_finding(
    peak: dict[str, Any],
    finding_type: str,
    title: str,
    justification: str,
    severity: str = "medium",
) -> dict[str, Any]:
    return {
        "id": f"{finding_type}-{peak['start_ms']}",
        "type": finding_type,
        "types": [finding_type],
        "severity": severity,
        "title": title,
        "first_seen": iso_from_ms(peak["start_ms"]),
        "last_seen": iso_from_ms(peak["end_ms"]),
        "services": [],
        "countries": [],
        "user_agents": [],
        "routes": [],
        "ips": [],
        "ip_count": 0,
        "user_count": 0,
        "sample_users": [],
        "event_count": peak["count"],
        "signals": [
            {
                "type": finding_type,
                "count": peak["peak"],
                "description": (
                    f"pico de {peak['peak']:,} eventos em uma janela; "
                    f"limiar {peak['threshold']} (média {peak['baseline']})"
                ),
            }
        ],
        "justification": justification,
        "recommendation": (
            "Comparar com a operação normal, verificar deploys e dependências "
            "externas e confirmar se o pico se repetiu em outros períodos."
        ),
        "related_log_ids": [],
    }


def _operational_findings(
    from_value: str | None,
    to_value: str | None,
    criteria: dict[str, Any],
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    window = criteria["error_window_minutes"]
    window_ms = window * 60_000
    sigma = criteria["error_sigma"]
    minute_where, minute_params = _period_where_minute(from_value, to_value)

    payment_series = _window_series(
        [
            (
                "event_minutes",
                f"{minute_where} AND event = 'checkout_payment_failed'",
                minute_params,
            ),
            (
                "log_minutes",
                f"{minute_where} AND service = 'payment-gateway' AND status >= 500",
                minute_params,
            ),
        ],
        window_ms,
    )
    for peak in _window_peaks(
        payment_series, window, sigma, criteria["payment_min_count"]
    )[:12]:
        findings.append(
            _operational_finding(
                peak,
                "payment_failure_peak",
                f"Pico de falhas de pagamento: {peak['peak']} eventos em {window} min",
                (
                    f"Na janela iniciada em {iso_from_ms(peak['start_ms'])} (UTC) foram "
                    f"registrados {peak['count']:,} eventos de falha de pagamento, com pico "
                    f"de {peak['peak']:,} em uma janela de {window} minutos. O limiar "
                    f"calculado foi {peak['threshold']} (média {peak['baseline']} ± "
                    f"{sigma}σ). É um pico relativo que merece investigação operacional, "
                    "sem indicação automática de ataque."
                ),
            )
        )

    for service in (
        "catalog-api",
        "payment-gateway",
        "checkout-service",
        "auth-service",
        "inventory-worker",
        "api-gateway",
    ):
        service_series = _window_series(
            [
                (
                    "log_minutes",
                    f"{minute_where} AND service = :svc AND status >= 500",
                    {**minute_params, "svc": service},
                )
            ],
            window_ms,
        )
        for peak in _window_peaks(
            service_series, window, sigma, criteria["error_min_count"]
        )[:6]:
            findings.append(
                _operational_finding(
                    peak,
                    "service_error_peak",
                    f"Pico relativo de erros 5xx em {service}",
                    (
                        f"O serviço {service} registrou {peak['count']:,} erros 5xx em "
                        f"torno de {iso_from_ms(peak['start_ms'])} (UTC), com pico de "
                        f"{peak['peak']:,} por janela de {window} min. Limiar "
                        f"{peak['threshold']} (média {peak['baseline']} ± {sigma}σ). "
                        "Evento suspeito para investigação operacional; não representa "
                        "necessariamente um incidente de segurança."
                    ),
                    severity="low",
                )
            )

    stock_series = _window_series(
        [
            (
                "event_minutes",
                f"{minute_where} AND event IN ('insufficient_stock', 'checkout_rejected')",
                minute_params,
            )
        ],
        window_ms,
    )
    for peak in _window_peaks(
        stock_series, window, sigma, criteria["stock_min_count"]
    )[:10]:
        findings.append(
            _operational_finding(
                peak,
                "stock_order_failure",
                "Concentração de rejeições por estoque insuficiente",
                (
                    f"Entre {iso_from_ms(peak['start_ms'])} e {iso_from_ms(peak['end_ms'])} "
                    f"(UTC) houve {peak['count']:,} eventos de estoque insuficiente/rejeição, "
                    f"com pico de {peak['peak']:,} por janela. Limiar {peak['threshold']}."
                ),
                severity="low",
            )
        )

    return findings


def _order_integrity(
    where: str, params: dict[str, Any], criteria: dict[str, Any]
) -> list[dict[str, Any]]:
    grace_ms = int(criteria["order_grace_minutes"]) * 60_000
    with engine.connect() as connection:
        max_ts = connection.execute(
            text(f"SELECT MAX(ts_epoch_ms) FROM logs WHERE {where}"), params
        ).scalar()
        if max_ts is None:
            return []
        max_ts = int(max_ts)
        rows = connection.execute(
            text(
                f"""
                SELECT order_id,
                       MAX(ts_epoch_ms) AS last_ts,
                       SUM(CASE WHEN event = 'payment_authorized' THEN 1 ELSE 0 END) AS authorized,
                       SUM(CASE WHEN event = 'purchase_completed' THEN 1 ELSE 0 END) AS completed,
                       SUM(CASE WHEN event IN ('checkout_payment_failed', 'checkout_rejected',
                                               'circuit_breaker_open') THEN 1 ELSE 0 END) AS failed
                FROM logs
                WHERE {where} AND order_id IS NOT NULL
                GROUP BY order_id
                HAVING authorized = 1 AND completed = 0 AND failed = 0
                """
            ),
            params,
        ).mappings().all()

    findings = []
    for row in rows:
        last_ts = int(row["last_ts"])
        if last_ts >= max_ts - grace_ms:
            continue
        findings.append(
            {
                "id": f"order-integrity-{row['order_id']}",
                "type": "order_integrity",
                "types": ["order_integrity"],
                "severity": "medium",
                "title": f"Pedido pago sem conclusão: {row['order_id']}",
                "first_seen": iso_from_ms(last_ts),
                "last_seen": iso_from_ms(last_ts),
                "services": [],
                "countries": [],
                "user_agents": [],
                "routes": [],
                "ips": [],
                "ip_count": 0,
                "user_count": 0,
                "sample_users": [],
                "event_count": 1,
                "signals": [
                    {
                        "type": "order_integrity",
                        "count": 1,
                        "description": "pagamento autorizado sem evento de conclusão após a carência",
                    }
                ],
                "justification": (
                    f"O pedido {row['order_id']} teve pagamento autorizado em "
                    f"{iso_from_ms(last_ts)} (UTC) e não registrou conclusão nem falha "
                    f"declarada dentro do período de carência de "
                    f"{criteria['order_grace_minutes']} minutos. Evento suspeito de "
                    "inconsistência de fluxo; merece investigação."
                ),
                "recommendation": (
                    "Verificar o estado do pedido no checkout e no payment-gateway e "
                    "confirmar se o evento de conclusão foi perdido ou está pendente."
                ),
                "related_log_ids": [],
            }
        )
    return findings[:50]


def _summary_stats(
    from_value: str | None, to_value: str | None
) -> dict[str, Any]:
    minute_where, minute_params = _period_where_minute(from_value, to_value)
    with engine.connect() as connection:
        base = connection.execute(
            text(
                f"""
                SELECT COALESCE(SUM(count), 0) AS total,
                       MIN(minute_ms) AS start_ms,
                       MAX(minute_ms) AS end_ms
                FROM log_minutes WHERE {minute_where}
                """
            ),
            minute_params,
        ).mappings().one()
        signals = connection.execute(
            text(
                f"""
                SELECT COALESCE(SUM(auth_failures), 0) AS auth_failures,
                       COALESCE(SUM(blocked_requests), 0) AS blocked,
                       COALESCE(SUM(rate_limited), 0) AS rate_limited
                FROM ip_minutes WHERE {minute_where}
                """
            ),
            minute_params,
        ).mappings().one()
        top_ips = connection.execute(
            text(
                f"""
                SELECT client_ip, country,
                       SUM(auth_failures) AS auth_failures,
                       SUM(blocked_requests) AS blocked,
                       SUM(rate_limited) AS rate_limited
                FROM ip_minutes
                WHERE {minute_where}
                GROUP BY client_ip, country
                HAVING auth_failures + blocked + rate_limited > 0
                ORDER BY auth_failures + blocked + rate_limited DESC
                LIMIT 10
                """
            ),
            minute_params,
        ).mappings().all()

    return {
        "total": int(base["total"] or 0),
        "start_ms": base["start_ms"],
        "end_ms": base["end_ms"],
        "auth_failures": int(signals["auth_failures"] or 0),
        "blocked": int(signals["blocked"] or 0),
        "rate_limited": int(signals["rate_limited"] or 0),
        "top_ips": [
            {
                "ip_masked": mask_ip(item["client_ip"]),
                "ip_key": ip_key(item["client_ip"]),
                "country": item["country"],
                "event_count": int(
                    (item["auth_failures"] or 0)
                    + (item["blocked"] or 0)
                    + (item["rate_limited"] or 0)
                ),
                "auth_failures": int(item["auth_failures"] or 0),
                "blocked_requests": int(item["blocked"] or 0),
                "rate_limited": int(item["rate_limited"] or 0),
            }
            for item in top_ips
        ],
    }


def build_audit(
    from_value: str | None = None,
    to_value: str | None = None,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    criteria = resolve_criteria(overrides)
    key = _cache_key("audit", from_value, to_value, criteria)
    cached = audit_cache.get(key)
    if cached is not None:
        return cached

    where, params = _period_where(from_value, to_value)
    stats = _summary_stats(from_value, to_value)

    candidates = _candidate_ips(from_value, to_value, criteria)
    rows = _load_ip_rows(candidates, where, params)

    rows_by_ip: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        rows_by_ip[row["client_ip"]].append(row)

    episodes: list[dict[str, Any]] = []
    for ip, ip_rows in rows_by_ip.items():
        episodes.extend(_build_episodes(ip, ip_rows, criteria))

    findings = _campaigns(episodes, criteria)
    findings.extend(_operational_findings(from_value, to_value, criteria))
    findings.extend(_order_integrity(where, params, criteria))
    findings.sort(
        key=lambda finding: (
            SEVERITY_RANK.get(finding["severity"], 3),
            -finding["event_count"],
            finding["first_seen"],
        )
    )

    by_severity: Counter = Counter(finding["severity"] for finding in findings)
    by_type: Counter = Counter()
    for finding in findings:
        for finding_type in finding["types"]:
            by_type[finding_type] += 1

    timeline_counter: Counter = Counter()
    for finding in findings:
        if finding["first_seen"]:
            timeline_counter[finding["first_seen"][:13] + ":00"] += 1
    timeline = [
        {"bucket": bucket, "count": count}
        for bucket, count in sorted(timeline_counter.items())
    ]

    campaign_ips = {
        item["ip_key"] for finding in findings for item in finding["ips"]
    }
    result = {
        "total_findings": len(findings),
        "by_severity": {
            "high": by_severity.get("high", 0),
            "medium": by_severity.get("medium", 0),
            "low": by_severity.get("low", 0),
            "info": by_severity.get("info", 0),
        },
        "by_type": dict(by_type),
        "suspicious_ips": len(campaign_ips),
        "auth_failures": stats["auth_failures"],
        "blocked_requests": stats["blocked"],
        "rate_limited": stats["rate_limited"],
        "payment_peaks": by_type.get("payment_failure_peak", 0),
        "period_start": iso_from_ms(stats["start_ms"]),
        "period_end": iso_from_ms(stats["end_ms"]),
        "timeline": timeline,
        "top_ips": stats["top_ips"],
        "signals": {
            "auth_failures": stats["auth_failures"],
            "blocked_requests": stats["blocked"],
            "rate_limited": stats["rate_limited"],
            "suspicious_ips": len(campaign_ips),
            "total_records": stats["total"],
        },
        "criteria": {
            "values": criteria,
            "descriptions": CRITERIA_DESCRIPTIONS,
            "note": (
                "Os critérios podem ser ajustados por variáveis de ambiente no "
                "backend/.env ou pela query string dos endpoints de auditoria."
            ),
        },
        "limitations": LIMITATIONS,
        "generated_at": utcnow_iso(),
        "findings": findings,
    }
    audit_cache.set(key, result)
    return result


def filter_findings(
    findings: list[dict[str, Any]],
    finding_type: str | None = None,
    severity: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    result = findings
    if finding_type:
        wanted = finding_type.lower()
        result = [item for item in result if wanted in item["types"]]
    if severity:
        result = [item for item in result if item["severity"] == severity.lower()]
    if q and q.strip():
        term = q.strip().lower()
        result = [
            item
            for item in result
            if term in item["title"].lower()
            or term in item["justification"].lower()
            or any(term in ip["ip_masked"] for ip in item["ips"])
            or any(term in route.lower() for route in item["routes"])
        ]
    return result
