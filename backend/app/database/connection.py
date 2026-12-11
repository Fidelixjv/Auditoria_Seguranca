"""Conexão SQLite, PRAGMAs e criação de tabelas/índices."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session, sessionmaker

from app.config import DATABASE_URL, DB_PATH
from app.database.models import Base

logger = logging.getLogger(__name__)

DB_PATH.parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 60},
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=60000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA temp_store=MEMORY")
        cursor.execute("PRAGMA mmap_size=268435456")
    finally:
        cursor.close()


ANALYTICAL_INDEXES: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS ix_logs_ts ON logs(ts_epoch_ms)",
    "CREATE INDEX IF NOT EXISTS ix_logs_level_ts ON logs(level, ts_epoch_ms)",
    "CREATE INDEX IF NOT EXISTS ix_logs_service_ts ON logs(service, ts_epoch_ms)",
    "CREATE INDEX IF NOT EXISTS ix_logs_status_ts ON logs(status, ts_epoch_ms)",
    "CREATE INDEX IF NOT EXISTS ix_logs_event_ts ON logs(event, ts_epoch_ms)",
    "CREATE INDEX IF NOT EXISTS ix_logs_ip_ts ON logs(client_ip, ts_epoch_ms)",
    "CREATE INDEX IF NOT EXISTS ix_logs_ip_minute ON logs(client_ip, minute_bucket)",
    "CREATE INDEX IF NOT EXISTS ix_logs_ipkey_ts ON logs(ip_key, ts_epoch_ms)",
    "CREATE INDEX IF NOT EXISTS ix_logs_user_ts ON logs(user_id, ts_epoch_ms)",
    "CREATE INDEX IF NOT EXISTS ix_logs_trace ON logs(trace_id)",
    "CREATE INDEX IF NOT EXISTS ix_logs_order ON logs(order_id)",
    "CREATE INDEX IF NOT EXISTS ix_logs_minute ON logs(minute_bucket)",
    "CREATE INDEX IF NOT EXISTS ix_logs_service_duration ON logs(service, duration_ms)",
    "CREATE INDEX IF NOT EXISTS ix_logs_duration ON logs(duration_ms)",
    "CREATE INDEX IF NOT EXISTS ix_logs_method ON logs(method)",
    "CREATE INDEX IF NOT EXISTS ix_logs_country ON logs(country)",
    "CREATE INDEX IF NOT EXISTS ix_log_minutes_minute ON log_minutes(minute_ms)",
    "CREATE INDEX IF NOT EXISTS ix_log_minutes_service ON log_minutes(service)",
    "CREATE INDEX IF NOT EXISTS ix_log_minutes_level ON log_minutes(level)",
    "CREATE INDEX IF NOT EXISTS ix_log_minutes_status ON log_minutes(status)",
    "CREATE INDEX IF NOT EXISTS ix_event_minutes_minute ON event_minutes(minute_ms)",
    "CREATE INDEX IF NOT EXISTS ix_event_minutes_event ON event_minutes(event)",
    "CREATE INDEX IF NOT EXISTS ix_ip_minutes_minute ON ip_minutes(minute_ms)",
    "CREATE INDEX IF NOT EXISTS ix_ip_minutes_ip ON ip_minutes(client_ip)",
    "CREATE INDEX IF NOT EXISTS ix_duration_buckets_service ON duration_buckets(service)",
    "CREATE INDEX IF NOT EXISTS ix_duration_buckets_hour ON duration_buckets(hour_bucket)",
    "CREATE INDEX IF NOT EXISTS ix_dimension_counts_dimension ON dimension_counts(dimension)",
)


def init_db(create_indexes: bool = True) -> None:
    """Cria tabelas e, opcionalmente, os índices analíticos."""
    Base.metadata.create_all(bind=engine)
    if create_indexes:
        ensure_analytical_indexes()


def ensure_analytical_indexes() -> None:
    with engine.begin() as conn:
        for statement in ANALYTICAL_INDEXES:
            conn.execute(text(statement))


def reset_logs_table() -> None:
    """Recria apenas a tabela de logs (usada na reimportação completa)."""
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS logs"))
    Base.metadata.tables["logs"].create(bind=engine)
    clear_aggregates()


AGGREGATE_TABLES: tuple[str, ...] = (
    "log_minutes",
    "event_minutes",
    "ip_minutes",
    "duration_buckets",
    "dimension_counts",
)


def clear_aggregates() -> None:
    with engine.begin() as conn:
        for table in AGGREGATE_TABLES:
            conn.execute(text(f"DELETE FROM {table}"))


def build_aggregates() -> dict[str, int]:
    """Recalcula os agregados a partir da tabela logs.

    Tudo é derivado dos registros reais; nada é estimado ou sintético.
    """
    statements = {
        "log_minutes": """
            INSERT INTO log_minutes
                (minute_bucket, minute_ms, service, level, status, count,
                 duration_sum, duration_max)
            SELECT minute_bucket,
                   MIN(ts_epoch_ms) - (MIN(ts_epoch_ms) % 60000),
                   service, level, status, COUNT(*), SUM(duration_ms), MAX(duration_ms)
            FROM logs
            GROUP BY minute_bucket, service, level, status
        """,
        "event_minutes": """
            INSERT INTO event_minutes
                (minute_bucket, minute_ms, event, service, status, count)
            SELECT minute_bucket,
                   MIN(ts_epoch_ms) - (MIN(ts_epoch_ms) % 60000),
                   event, service, status, COUNT(*)
            FROM logs
            GROUP BY minute_bucket, event, service, status
        """,
        "ip_minutes": """
            INSERT INTO ip_minutes
                (client_ip, country, minute_bucket, minute_ms, total, auth_failures,
                 blocked_requests, rate_limited)
            SELECT client_ip, MIN(country), minute_bucket,
                   MIN(ts_epoch_ms) - (MIN(ts_epoch_ms) % 60000),
                   COUNT(*),
                   SUM(CASE WHEN status = 401 THEN 1 ELSE 0 END),
                   SUM(CASE WHEN status = 403 THEN 1 ELSE 0 END),
                   SUM(CASE WHEN status = 429 THEN 1 ELSE 0 END)
            FROM logs
            GROUP BY client_ip, minute_bucket
        """,
        "duration_buckets": """
            INSERT INTO duration_buckets (hour_bucket, service, duration_ms, count)
            SELECT hour_bucket, service, duration_ms, COUNT(*)
            FROM logs
            GROUP BY hour_bucket, service, duration_ms
        """,
    }
    with engine.begin() as conn:
        for table in AGGREGATE_TABLES:
            conn.execute(text(f"DELETE FROM {table}"))
        for statement in statements.values():
            conn.execute(text(statement))
        for dimension, column in (
            ("country", "country"),
            ("method", "method"),
            ("route", "route"),
            ("user_agent", "user_agent"),
            ("host", "host"),
        ):
            conn.execute(
                text(
                    f"INSERT INTO dimension_counts (dimension, value, count) "
                    f"SELECT :dimension, {column}, COUNT(*) FROM logs "
                    f"GROUP BY {column}"
                ),
                {"dimension": dimension},
            )
    return {table: table_count(table) for table in AGGREGATE_TABLES}



@contextmanager
def get_connection() -> Iterator[Connection]:
    with engine.connect() as connection:
        yield connection


@contextmanager
def get_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def table_count(table: str = "logs") -> int:
    with engine.connect() as connection:
        return int(connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar() or 0)
