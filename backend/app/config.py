"""Configuração central do backend.

Os caminhos são resolvidos a partir da raiz do projeto, permitindo executar
a API tanto a partir da pasta backend/ quanto da raiz.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"

# .env do backend tem prioridade; um .env na raiz também é aceito.
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(ROOT_DIR / ".env")


def _resolve_path(value: str | None, default: Path) -> Path:
    if not value:
        return default.resolve()
    path = Path(value)
    if not path.is_absolute():
        path = ROOT_DIR / path
    return path.resolve()


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_list(name: str, default: str) -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


DATA_DIR = _resolve_path(os.getenv("DATA_DIR"), ROOT_DIR / "data")
SOURCE_FILE = _resolve_path(
    os.getenv("SOURCE_FILE"), DATA_DIR / "ecommerce_ds_bc740848e8f7.jsonl.gz"
)
DB_PATH = _resolve_path(os.getenv("DATABASE_PATH"), DATA_DIR / "ecommerce_logs.db")

DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{DB_PATH.as_posix()}"
IP_HASH_SALT = os.getenv("IP_HASH_SALT", "dashboard-logs-local-salt")
CORS_ORIGINS = _env_list(
    "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
)

IMPORT_BATCH_SIZE = max(500, _env_int("IMPORT_BATCH_SIZE", 5000))


@dataclass(frozen=True)
class AuditDefaults:
    auth_fail_min_episode: int = 50
    blocked_min_episode: int = 20
    rate_limit_min_episode: int = 50
    burst_min_requests_per_minute: int = 40
    episode_gap_minutes: int = 15
    coordination_window_minutes: int = 5
    coordination_min_ips: int = 3
    error_window_minutes: int = 5
    error_sigma: float = 3.0
    error_min_count: int = 25
    payment_min_count: int = 30
    stock_min_count: int = 20
    order_grace_minutes: int = 10


AUDIT_DEFAULTS = AuditDefaults(
    auth_fail_min_episode=_env_int("AUTH_FAIL_MIN_EPISODE", 50),
    blocked_min_episode=_env_int("BLOCKED_MIN_EPISODE", 20),
    rate_limit_min_episode=_env_int("RATE_LIMIT_MIN_EPISODE", 50),
    burst_min_requests_per_minute=_env_int("BURST_MIN_REQUESTS_PER_MINUTE", 40),
    episode_gap_minutes=_env_int("EPISODE_GAP_MINUTES", 15),
    coordination_window_minutes=_env_int("COORDINATION_WINDOW_MINUTES", 5),
    coordination_min_ips=_env_int("COORDINATION_MIN_IPS", 3),
    error_window_minutes=_env_int("ERROR_WINDOW_MINUTES", 5),
    error_sigma=_env_float("ERROR_SIGMA", 3.0),
    error_min_count=_env_int("ERROR_MIN_COUNT", 25),
    payment_min_count=_env_int("PAYMENT_MIN_COUNT", 30),
    stock_min_count=_env_int("STOCK_MIN_COUNT", 20),
    order_grace_minutes=_env_int("ORDER_GRACE_MINUTES", 10),
)

AUDIT_CACHE_TTL = _env_int("AUDIT_CACHE_TTL_SECONDS", 60)
DASHBOARD_CACHE_TTL = _env_int("DASHBOARD_CACHE_TTL_SECONDS", 60)
