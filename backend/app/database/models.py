"""Modelos SQLAlchemy do dashboard."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Log(Base):
    """Um evento/requisição do arquivo original, enriquecido para consulta."""

    __tablename__ = "logs"
    __table_args__ = (
        UniqueConstraint("record_hash", name="uq_logs_record_hash"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Tempo
    ts_epoch_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp_iso: Mapped[str] = mapped_column(String(32), nullable=False)
    minute_bucket: Mapped[str] = mapped_column(String(16), nullable=False)
    hour_bucket: Mapped[str] = mapped_column(String(13), nullable=False)

    # Classificação
    level: Mapped[str] = mapped_column(String(8), nullable=False)
    service: Mapped[str] = mapped_column(String(64), nullable=False)
    environment: Mapped[str] = mapped_column(String(32), nullable=False)
    host: Mapped[str] = mapped_column(String(64), nullable=False)

    # Rastreamento
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    span_id: Mapped[str] = mapped_column(String(64), nullable=False)
    parent_span_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Origem (IP completo fica apenas no banco; a API devolve mascarado)
    client_ip: Mapped[str] = mapped_column(String(64), nullable=False)
    client_ip_masked: Mapped[str] = mapped_column(String(64), nullable=False)
    ip_key: Mapped[str] = mapped_column(String(32), nullable=False)
    country: Mapped[str] = mapped_column(String(8), nullable=False)

    # Requisição
    method: Mapped[str] = mapped_column(String(12), nullable=False)
    route: Mapped[str] = mapped_column(String(256), nullable=False)
    status: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)

    # Usuário / negócio
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event: Mapped[str] = mapped_column(String(64), nullable=False)
    order_value: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str] = mapped_column(String(256), nullable=False)
    dataset_id: Mapped[str] = mapped_column(String(64), nullable=False)

    # Deduplicação
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class ImportJob(Base):
    """Estado e contadores de cada importação."""

    __tablename__ = "import_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    file_name: Mapped[str] = mapped_column(String(256), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    stage: Mapped[str] = mapped_column(String(48), nullable=False, default="preparando")

    total_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    read_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    imported_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ignored_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    invalid_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    invalid_samples: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class LogMinute(Base):
    """Agregado por minuto/serviço/nível/status, derivado de logs.

    Existe apenas para acelerar o dashboard; todos os números continuam
    sendo somas exatas dos registros importados.
    """

    __tablename__ = "log_minutes"
    __table_args__ = (
        UniqueConstraint(
            "minute_bucket", "service", "level", "status", name="uq_log_minutes"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    minute_bucket: Mapped[str] = mapped_column(String(16), nullable=False)
    minute_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    service: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[int] = mapped_column(Integer, nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_sum: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_max: Mapped[int] = mapped_column(Integer, nullable=False)


class EventMinute(Base):
    """Agregado por minuto/evento/serviço/status para regras operacionais."""

    __tablename__ = "event_minutes"
    __table_args__ = (
        UniqueConstraint(
            "minute_bucket", "event", "service", "status", name="uq_event_minutes"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    minute_bucket: Mapped[str] = mapped_column(String(16), nullable=False)
    minute_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    event: Mapped[str] = mapped_column(String(64), nullable=False)
    service: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[int] = mapped_column(Integer, nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False)


class IpMinute(Base):
    """Atividade por IP/minuto, usada pelo motor de auditoria."""

    __tablename__ = "ip_minutes"
    __table_args__ = (
        UniqueConstraint("client_ip", "minute_bucket", name="uq_ip_minutes"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_ip: Mapped[str] = mapped_column(String(64), nullable=False)
    country: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    minute_bucket: Mapped[str] = mapped_column(String(16), nullable=False)
    minute_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    total: Mapped[int] = mapped_column(Integer, nullable=False)
    auth_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    blocked_requests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rate_limited: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class DurationBucket(Base):
    """Histograma horário de duração por serviço para cálculo de p95."""

    __tablename__ = "duration_buckets"
    __table_args__ = (
        UniqueConstraint("hour_bucket", "service", "duration_ms", name="uq_duration_buckets"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    hour_bucket: Mapped[str] = mapped_column(String(13), nullable=False)
    service: Mapped[str] = mapped_column(String(64), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False)


class DimensionCount(Base):
    """Contagens de dimensões pequenas para alimentar os filtros."""

    __tablename__ = "dimension_counts"
    __table_args__ = (
        UniqueConstraint("dimension", "value", name="uq_dimension_counts"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dimension: Mapped[str] = mapped_column(String(32), nullable=False)
    value: Mapped[str] = mapped_column(String(256), nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False)
