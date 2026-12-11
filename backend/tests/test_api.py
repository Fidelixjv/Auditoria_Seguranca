"""Testes de integração da API com um dataset de valores conhecidos."""

from __future__ import annotations

import pytest

AUDIT_OVERRIDES = {
    "auth_fail_min": 3,
    "blocked_min": 1,
    "rate_limit_min": 1,
    "burst_min": 100,
    "coordination_window": 30,
    "coordination_min_ips": 3,
    "payment_min_count": 1,
    "error_min_count": 1,
    "stock_min_count": 1,
    "error_sigma": 0,
}


def test_health_reporta_banco_e_origem(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"]["ok"] is True
    assert payload["logs_in_database"] == 14
    assert payload["source_file"]["exists"] is True


def test_summary_usa_contagens_exatas_do_arquivo(client, expected):
    response = client.get("/api/dashboard/summary")
    assert response.status_code == 200
    data = response.json()

    assert data["total_records"] == expected["total"]
    assert data["total_requests"] == expected["total"]
    assert data["info_count"] == expected["info"]
    assert data["warn_count"] == expected["warn"]
    assert data["error_count"] == expected["error"]
    assert data["http_errors"] == expected["http_errors"]
    assert data["server_errors"] == expected["server_errors"]
    assert data["avg_duration_ms"] == expected["avg"]
    assert data["p95_duration_ms"] == expected["p95"]
    assert data["services_count"] == len(expected["services"])
    assert data["hosts_count"] == 1
    assert data["period_start"] == expected["period_start"]
    assert data["period_end"] == expected["period_end"]
    assert data["has_data"] is True


def test_summary_respeita_filtros_de_servico_e_nivel(client):
    data = client.get(
        "/api/dashboard/summary", params={"service": "catalog-api", "level": "WARN"}
    ).json()
    assert data["total_records"] == 5
    assert data["info_count"] == 0
    assert data["warn_count"] == 5
    assert data["error_count"] == 0


def test_charts_reproduzem_numeros_do_summary(client, expected):
    response = client.get("/api/dashboard/charts", params={"interval": "minute"})
    assert response.status_code == 200
    data = response.json()

    levels = {item["level"]: item["count"] for item in data["levels"]}
    assert levels == {
        "INFO": expected["info"],
        "WARN": expected["warn"],
        "ERROR": expected["error"],
    }

    assert sum(point["total"] for point in data["time_series"]) == expected["total"]
    assert sum(point["http_errors"] for point in data["time_series"]) == expected["http_errors"]
    assert sum(point["server_errors"] for point in data["time_series"]) == expected["server_errors"]

    services = {item["service"]: item for item in data["services"]}
    assert set(services) == set(expected["services"])
    for name, stats in expected["services"].items():
        item = services[name]
        assert item["count"] == stats["count"]
        assert item["error_count"] == stats["errors"]
        assert item["server_errors"] == stats["server_errors"]
        assert item["avg_duration_ms"] == stats["avg"]
        assert item["p95_duration_ms"] == stats["p95"]
        assert item["max_duration_ms"] == stats["max"]

    statuses = {item["status"]: item["count"] for item in data["status_codes"]}
    assert statuses[401] == 3
    assert statuses[403] == 2
    assert statuses[500] == 2
    assert sum(statuses.values()) == expected["total"]


def test_charts_com_intervalo_por_minuto(client):
    data = client.get("/api/dashboard/charts", params={"interval": "minute"}).json()
    assert data["interval"] == "minute"
    assert len(data["time_series"]) == 6
    assert data["time_series"][0]["bucket"] == "2026-01-01T10:00"


def test_filters_lista_dimensoes_reais(client):
    data = client.get("/api/dashboard/filters").json()
    assert data["total_records"] == 14
    assert {item["value"] for item in data["services"]} == {
        "checkout-service",
        "catalog-api",
        "payment-gateway",
        "api-gateway",
        "inventory-worker",
    }
    countries = {item["value"]: item["count"] for item in data["countries"]}
    assert countries == {"BR": 13, "US": 1}
    assert data["period_start"] == "2026-01-01T10:00:00.100Z"
    assert data["period_end"] == "2026-01-01T10:05:30.000Z"


def test_logs_paginacao_e_ordenacao(client):
    first = client.get("/api/logs", params={"page": 1, "page_size": 5}).json()
    assert first["total"] == 14
    assert first["pages"] == 3
    assert first["has_prev"] is False
    assert first["has_next"] is True
    assert len(first["items"]) == 5
    assert first["items"][0]["event"] == "product_viewed"  # 10:05:30, mais recente
    assert first["items"][1]["event"] == "checkout_payment_failed"

    last = client.get("/api/logs", params={"page": 3, "page_size": 5}).json()
    assert len(last["items"]) == 4
    assert last["has_next"] is False
    assert last["has_prev"] is True


def test_logs_ordenacao_por_duracao(client):
    data = client.get(
        "/api/logs", params={"sort": "duration", "order": "asc", "page_size": 3}
    ).json()
    durations = [item["duration_ms"] for item in data["items"]]
    assert durations == [20, 20, 30]


@pytest.mark.parametrize(
    ("params", "total"),
    [
        ({"level": "ERROR"}, 3),
        ({"level": "WARN"}, 8),
        ({"service": "payment-gateway"}, 2),
        ({"status": "401"}, 3),
        ({"event": "login_failed"}, 3),
        ({"country": "US"}, 1),
        ({"method": "POST"}, 8),
    ],
)
def test_logs_filtros(client, params, total):
    data = client.get("/api/logs", params=params).json()
    assert data["total"] == total
    assert len(data["items"]) == min(total, 50)


@pytest.mark.parametrize(
    ("term", "total"),
    [
        ("aaaaaaaaaaaaaaaa", 2),
        ("ord_1001", 1),
        ("usr_ana", 2),
        ("10.0.0.1", 5),
        ("login", 3),
    ],
)
def test_logs_busca_textual(client, term, total):
    data = client.get("/api/logs", params={"q": term}).json()
    assert data["total"] == total


def test_logs_filtro_por_periodo(client):
    data = client.get(
        "/api/logs",
        params={"from": "2026-01-01T10:04:00Z", "to": "2026-01-01T10:05:59Z"},
    ).json()
    assert data["total"] == 3
    assert {item["event"] for item in data["items"]} == {
        "insufficient_stock",
        "checkout_payment_failed",
        "product_viewed",
    }


def test_log_detail_traz_timeline_e_resumo_do_pedido(client):
    listing = client.get("/api/logs", params={"q": "ord_1001"}).json()
    log_id = listing["items"][0]["id"]

    detail = client.get(f"/api/logs/{log_id}").json()
    assert detail["record"]["event"] == "purchase_completed"
    assert detail["record"]["order_id"] == "ord_1001"
    assert detail["record"]["order_value"] == 50
    assert detail["order_summary"]["completed"] is True
    assert detail["order_summary"]["total_value"] == 50
    assert detail["order_summary"]["events"] == 1
    assert any(item["id"] == log_id for item in detail["trace_timeline"])


def test_log_detail_inexistente_retorna_404(client):
    assert client.get("/api/logs/999999").status_code == 404


def test_api_nao_expoe_ip_completo(client):
    body = client.get("/api/logs", params={"page_size": 200}).text
    for full_ip in ("10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4", "2001:db8::1"):
        assert full_ip not in body
    assert "10.0.0.xxx" in body


def test_auditoria_padrao_nao_rotula_ruido_pequeno(client):
    data = client.get("/api/audit/summary").json()
    assert data["total_findings"] == 0
    assert data["suspicious_ips"] == 0


def test_auditoria_com_limiares_ajustados_detecta_eventos(client):
    data = client.get("/api/audit/summary", params=AUDIT_OVERRIDES).json()

    assert data["suspicious_ips"] == 3
    assert data["auth_failures"] == 3
    assert data["blocked_requests"] == 2
    assert data["rate_limited"] == 1
    assert data["total_findings"] >= 5

    by_type = data["by_type"]
    for expected_type in (
        "coordinated_activity",
        "payment_failure_peak",
        "service_error_peak",
        "stock_order_failure",
    ):
        assert by_type.get(expected_type, 0) >= 1

    assert data["criteria"]["values"]["auth_fail_min_episode"] == 3
    assert data["criteria"]["values"]["coordination_min_ips"] == 3
    assert data["limitations"]
    assert len(data["top_ips"]) == 3


def test_auditoria_mascara_ips_nos_achados(client):
    data = client.get(
        "/api/audit/events", params={"page_size": 100, **AUDIT_OVERRIDES}
    ).json()
    assert data["total"] >= 5
    assert data["items"]

    campaign = next(
        item for item in data["items"] if item["type"] == "coordinated_activity"
    )
    assert campaign["ip_count"] == 3
    assert campaign["event_count"] == 10
    assert "merece investigação" in campaign["justification"]
    assert "não afirma que houve ataque" in campaign["justification"]
    for ip in campaign["ips"]:
        assert ip["ip_masked"].endswith("xxx")
        assert "10.0.0.1" not in ip["ip_masked"]
        assert len(ip["ip_key"]) == 12


def test_auditoria_filtra_por_tipo_severidade_e_busca(client):
    by_type = client.get(
        "/api/audit/events",
        params={"type": "coordinated_activity", **AUDIT_OVERRIDES},
    ).json()
    assert by_type["total"] == 1

    by_severity = client.get(
        "/api/audit/events", params={"severity": "low", **AUDIT_OVERRIDES}
    ).json()
    assert by_severity["total"] >= 1
    assert all(item["severity"] == "low" for item in by_severity["items"])

    by_search = client.get(
        "/api/audit/events", params={"q": "10.0.0", **AUDIT_OVERRIDES}
    ).json()
    assert by_search["total"] == 1


def test_auditoria_documenta_criterios(client):
    data = client.get("/api/audit/rules").json()
    assert data["defaults"]["auth_fail_min_episode"] == 50
    assert data["defaults"]["episode_gap_minutes"] == 15
    assert "credential_abuse" in data["descriptions"]
    assert any("não" in item.lower() for item in data["limitations"])


def test_import_status_reflete_ultimo_job(client):
    data = client.get("/api/import/status").json()
    assert data["status"] == "completed"
    assert data["logs_in_database"] == 14
    assert data["imported_count"] == 14
    assert data["invalid_count"] == 3
    assert data["progress_percent"] == 100.0
