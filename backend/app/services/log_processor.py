"""Importação streaming do arquivo JSONL.gz.

Regras principais:
- o arquivo é lido linha a linha, sem carregar os 2M de registros em memória;
- lotes de 5.000 registros são gravados com INSERT OR IGNORE;
- o hash da linha + índice único tornam a importação idempotente;
- linhas inválidas são contadas e amostradas sem interromper o processamento;
- o progresso é persistido em import_jobs e exposto pela API.
"""

from __future__ import annotations

import argparse
import gzip
import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text

from app.config import IMPORT_BATCH_SIZE, SOURCE_FILE
from app.database.connection import (
    SessionLocal,
    build_aggregates,
    engine,
    ensure_analytical_indexes,
    init_db,
    reset_logs_table,
    table_count,
)
from app.database.models import ImportJob
from app.utils.cache import clear_all_caches
from app.utils.privacy import hash_file, ip_key, mask_ip, record_hash
from app.utils.time_utils import (
    hour_bucket_from_iso,
    iso_from_ms,
    minute_bucket_from_iso,
    normalize_iso,
    to_epoch_ms,
)

INSERT_SQL = """
INSERT OR IGNORE INTO logs (
    ts_epoch_ms, timestamp_iso, minute_bucket, hour_bucket,
    level, service, environment, host,
    trace_id, span_id, parent_span_id,
    client_ip, client_ip_masked, ip_key, country,
    method, route, status, duration_ms,
    user_id, event, order_value, order_id, user_agent, dataset_id,
    record_hash
) VALUES (
    ?, ?, ?, ?,
    ?, ?, ?, ?,
    ?, ?, ?,
    ?, ?, ?, ?,
    ?, ?, ?, ?,
    ?, ?, ?, ?, ?, ?,
    ?
)
"""

REQUIRED_STRINGS = (
    "timestamp",
    "level",
    "service",
    "environment",
    "host",
    "trace_id",
    "span_id",
    "client_ip",
    "country",
    "method",
    "route",
    "user_id",
    "event",
    "user_agent",
    "dataset_id",
)

VALID_LEVELS = {"INFO", "WARN", "ERROR", "DEBUG", "TRACE"}

JOB_UPDATE_SQL = """
UPDATE import_jobs SET
    status = :status,
    stage = :stage,
    processed_bytes = :processed_bytes,
    read_count = :read_count,
    imported_count = :imported_count,
    ignored_count = :ignored_count,
    invalid_count = :invalid_count,
    invalid_samples = :invalid_samples,
    started_at = :started_at,
    finished_at = :finished_at,
    duration_seconds = :duration_seconds,
    error_message = :error_message
WHERE id = :id
"""


class ImportInProgress(RuntimeError):
    pass


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now_utc().strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _clean_text(value: Any, field: str, max_length: int = 512) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"campo '{field}' ausente ou vazio")
    return value.strip()[:max_length]


def transform_record(record: Any, line_number: int, raw_line: bytes) -> tuple:
    """Valida e converte uma linha JSON para a tupla do INSERT."""
    if not isinstance(record, dict):
        raise ValueError("linha não é um objeto JSON")

    for field in REQUIRED_STRINGS:
        if field not in record:
            raise ValueError(f"campo obrigatório ausente: {field}")

    timestamp_raw = _clean_text(record.get("timestamp"), "timestamp", 64)
    timestamp_iso = normalize_iso(timestamp_raw)
    ts_epoch_ms = to_epoch_ms(timestamp_raw)

    level = _clean_text(record.get("level"), "level", 16).upper()
    if level not in VALID_LEVELS:
        raise ValueError(f"level inválido: {level}")

    status_raw = record.get("status")
    if isinstance(status_raw, bool) or not isinstance(status_raw, (int, float)):
        raise ValueError("status não numérico")
    status = int(status_raw)
    if not 100 <= status <= 599:
        raise ValueError(f"status fora da faixa HTTP: {status}")

    duration_raw = record.get("duration_ms")
    if isinstance(duration_raw, bool) or not isinstance(duration_raw, (int, float)):
        raise ValueError("duration_ms não numérico")
    duration_ms = int(duration_raw)
    if duration_ms < 0 or duration_ms > 3_600_000:
        raise ValueError(f"duration_ms fora da faixa: {duration_ms}")

    order_value_raw = record.get("order_value", 0)
    if order_value_raw is None:
        order_value_raw = 0
    if isinstance(order_value_raw, bool) or not isinstance(
        order_value_raw, (int, float)
    ):
        raise ValueError("order_value não numérico")
    order_value = float(order_value_raw)
    if order_value < 0:
        raise ValueError("order_value negativo")

    order_id = record.get("order_id")
    if order_id is not None and not isinstance(order_id, str):
        raise ValueError("order_id inválido")
    order_id = order_id.strip() if order_id else None

    parent_span_id = record.get("parent_span_id")
    if parent_span_id is not None and not isinstance(parent_span_id, str):
        raise ValueError("parent_span_id inválido")
    parent_span_id = parent_span_id.strip() if parent_span_id else None

    client_ip = _clean_text(record.get("client_ip"), "client_ip", 64)
    service = _clean_text(record.get("service"), "service", 64)
    event = _clean_text(record.get("event"), "event", 64)
    route = _clean_text(record.get("route"), "route", 256)

    return (
        ts_epoch_ms,
        timestamp_iso,
        minute_bucket_from_iso(timestamp_iso),
        hour_bucket_from_iso(timestamp_iso),
        level,
        service,
        _clean_text(record.get("environment"), "environment", 32),
        _clean_text(record.get("host"), "host", 64),
        _clean_text(record.get("trace_id"), "trace_id", 64),
        _clean_text(record.get("span_id"), "span_id", 64),
        parent_span_id,
        client_ip,
        mask_ip(client_ip),
        ip_key(client_ip),
        _clean_text(record.get("country"), "country", 8),
        _clean_text(record.get("method"), "method", 12).upper(),
        route,
        status,
        duration_ms,
        _clean_text(record.get("user_id"), "user_id", 64),
        event,
        order_value,
        order_id,
        _clean_text(record.get("user_agent"), "user_agent", 256),
        _clean_text(record.get("dataset_id"), "dataset_id", 64),
        record_hash(raw_line),
    )


def create_job(path: Path, file_hash: str, reset: bool = False) -> int:
    with SessionLocal() as session:
        job = ImportJob(
            file_name=path.name,
            file_path=str(path),
            file_hash=file_hash,
            file_size=path.stat().st_size,
            status="pending",
            stage="na fila" if not reset else "preparando reimportação",
            total_bytes=path.stat().st_size,
        )
        session.add(job)
        session.commit()
        session.refresh(job)
        return int(job.id)


def get_job(job_id: int | None) -> ImportJob | None:
    with SessionLocal() as session:
        if job_id is not None:
            return session.get(ImportJob, job_id)
        return session.scalars(
            select(ImportJob).order_by(ImportJob.id.desc()).limit(1)
        ).first()


def get_last_completed_job(file_hash: str) -> ImportJob | None:
    with SessionLocal() as session:
        return session.scalars(
            select(ImportJob)
            .where(
                ImportJob.file_hash == file_hash,
                ImportJob.status == "completed",
            )
            .order_by(ImportJob.id.desc())
            .limit(1)
        ).first()


def update_job(job_id: int, **values: Any) -> None:
    allowed = {
        "status",
        "stage",
        "processed_bytes",
        "read_count",
        "imported_count",
        "ignored_count",
        "invalid_count",
        "invalid_samples",
        "started_at",
        "finished_at",
        "duration_seconds",
        "error_message",
    }
    clean = {key: value for key, value in values.items() if key in allowed}
    if not clean:
        return
    with SessionLocal() as session:
        job = session.get(ImportJob, job_id)
        if job is None:
            return
        for key, value in clean.items():
            setattr(job, key, value)
        session.commit()


def run_import(
    job_id: int,
    path: Path,
    force: bool = False,
    reset: bool = False,
    progress_callback=None,
) -> dict[str, Any]:
    """Executa a importação de forma síncrona (usada pela thread e pela CLI)."""
    started = _now_utc()
    started_iso = started.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    counters = {
        "read_count": 0,
        "imported_count": 0,
        "ignored_count": 0,
        "invalid_count": 0,
    }
    invalid_samples: list[dict[str, Any]] = []
    processed_bytes = 0
    total_bytes = path.stat().st_size

    if not path.exists():
        update_job(
            job_id,
            status="failed",
            stage="falhou",
            finished_at=_now_iso(),
            error_message=f"arquivo não encontrado: {path}",
        )
        raise FileNotFoundError(path)

    if reset:
        update_job(job_id, status="running", stage="recriando tabela", started_at=started)
        reset_logs_table()
    else:
        update_job(job_id, status="running", stage="lendo arquivo", started_at=started)

    init_db(create_indexes=False)

    raw_file = path.open("rb")
    gzip_file = gzip.GzipFile(fileobj=raw_file, mode="rb")
    dbapi = engine.raw_connection()
    cursor = dbapi.cursor()
    try:
        cursor.execute("PRAGMA synchronous=OFF")
        cursor.execute("PRAGMA temp_store=MEMORY")
        cursor.execute("PRAGMA cache_size=-131072")

        batch: list[tuple] = []
        line_number = 0

        for raw_line in gzip_file:
            line_number += 1
            stripped = raw_line.strip()
            if not stripped:
                continue
            counters["read_count"] += 1

            try:
                parsed = json.loads(stripped)
                batch.append(transform_record(parsed, line_number, stripped))
            except Exception as exc:  # noqa: BLE001 - uma linha inválida não para o job
                counters["invalid_count"] += 1
                if len(invalid_samples) < 20:
                    invalid_samples.append(
                        {
                            "line": line_number,
                            "error": str(exc)[:300],
                            "preview": stripped[:180].decode("utf-8", errors="replace"),
                        }
                    )

            if len(batch) >= IMPORT_BATCH_SIZE:
                before = dbapi.total_changes
                cursor.executemany(INSERT_SQL, batch)
                inserted = dbapi.total_changes - before
                counters["imported_count"] += inserted
                counters["ignored_count"] += len(batch) - inserted
                batch.clear()
                processed_bytes = min(raw_file.tell(), total_bytes)
                now = _now_utc()
                elapsed = max((now - started).total_seconds(), 0.001)
                cursor.execute(
                    JOB_UPDATE_SQL,
                    {
                        "id": job_id,
                        "status": "running",
                        "stage": "importando registros",
                        "processed_bytes": processed_bytes,
                        "read_count": counters["read_count"],
                        "imported_count": counters["imported_count"],
                        "ignored_count": counters["ignored_count"],
                        "invalid_count": counters["invalid_count"],
                        "invalid_samples": json.dumps(invalid_samples, ensure_ascii=False),
                        "started_at": started_iso,
                        "finished_at": None,
                        "duration_seconds": None,
                        "error_message": None,
                    },
                )
                dbapi.commit()
                if progress_callback:
                    progress_callback(
                        {
                            **counters,
                            "processed_bytes": processed_bytes,
                            "total_bytes": total_bytes,
                            "elapsed_seconds": elapsed,
                            "records_per_second": counters["read_count"] / elapsed,
                        }
                    )

        if batch:
            before = dbapi.total_changes
            cursor.executemany(INSERT_SQL, batch)
            inserted = dbapi.total_changes - before
            counters["imported_count"] += inserted
            counters["ignored_count"] += len(batch) - inserted

        processed_bytes = total_bytes
        dbapi.commit()
        # PRAGMA synchronous só pode mudar fora de uma transação.
        cursor.execute("PRAGMA synchronous=NORMAL")
        dbapi.commit()

        # Criação dos índices analíticos depois do bulk load.
        update_job(
            job_id,
            status="indexing",
            stage="criando índices",
            processed_bytes=total_bytes,
            read_count=counters["read_count"],
            imported_count=counters["imported_count"],
            ignored_count=counters["ignored_count"],
            invalid_count=counters["invalid_count"],
            invalid_samples=json.dumps(invalid_samples, ensure_ascii=False),
        )
        dbapi.commit()
        ensure_analytical_indexes()
        update_job(job_id, status="indexing", stage="criando agregados")
        build_aggregates()
        cursor.execute("ANALYZE")
        cursor.execute("PRAGMA optimize")
        dbapi.commit()

        finished = _now_utc()
        duration = max((finished - started).total_seconds(), 0.001)
        update_job(
            job_id,
            status="completed",
            stage="concluído",
            processed_bytes=total_bytes,
            read_count=counters["read_count"],
            imported_count=counters["imported_count"],
            ignored_count=counters["ignored_count"],
            invalid_count=counters["invalid_count"],
            invalid_samples=json.dumps(invalid_samples, ensure_ascii=False),
            finished_at=finished,
            duration_seconds=duration,
        )
        clear_all_caches()
        result = {
            **counters,
            "status": "completed",
            "duration_seconds": duration,
            "total_bytes": total_bytes,
        }
        if progress_callback:
            progress_callback(
                {
                    **counters,
                    "processed_bytes": total_bytes,
                    "total_bytes": total_bytes,
                    "elapsed_seconds": duration,
                    "records_per_second": counters["read_count"] / duration,
                    "status": "completed",
                }
            )
        return result
    except Exception as exc:  # noqa: BLE001
        try:
            dbapi.rollback()
        except Exception:
            pass
        finished = _now_utc()
        duration = max((finished - started).total_seconds(), 0.001)
        update_job(
            job_id,
            status="failed",
            stage="falhou",
            processed_bytes=processed_bytes,
            read_count=counters["read_count"],
            imported_count=counters["imported_count"],
            ignored_count=counters["ignored_count"],
            invalid_count=counters["invalid_count"],
            invalid_samples=json.dumps(invalid_samples, ensure_ascii=False),
            finished_at=finished,
            duration_seconds=duration,
            error_message=str(exc)[:1000],
        )
        raise
    finally:
        try:
            cursor.close()
        except Exception:
            pass
        try:
            dbapi.close()
        except Exception:
            pass
        try:
            gzip_file.close()
        except Exception:
            pass
        try:
            raw_file.close()
        except Exception:
            pass


def serialize_job(job: ImportJob | None) -> dict[str, Any]:
    if job is None:
        return {
            "id": None,
            "file_name": None,
            "status": "idle",
            "stage": "aguardando",
            "progress_percent": 0.0,
            "processed_bytes": 0,
            "total_bytes": 0,
            "read_count": 0,
            "imported_count": 0,
            "ignored_count": 0,
            "invalid_count": 0,
            "records_per_second": 0.0,
            "eta_seconds": None,
            "started_at": None,
            "finished_at": None,
            "duration_seconds": None,
            "error_message": None,
            "invalid_samples": [],
            "logs_in_database": table_count("logs"),
        }

    now = _now_utc()
    started = job.started_at
    if started is not None and started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    elapsed = (
        max((now - started).total_seconds(), 0.001)
        if started is not None and job.status in {"running", "indexing"}
        else (job.duration_seconds or 0.0)
    )

    if job.status == "completed":
        percent = 100.0
    elif job.status == "indexing":
        percent = 100.0
    elif job.total_bytes > 0:
        percent = min(99.5, job.processed_bytes / job.total_bytes * 100.0)
    else:
        percent = 0.0

    rate = job.read_count / elapsed if elapsed > 0 else 0.0
    eta = None
    if job.status == "running" and job.processed_bytes > 0 and job.total_bytes > 0:
        bytes_per_second = job.processed_bytes / elapsed
        if bytes_per_second > 0:
            eta = max(0, int((job.total_bytes - job.processed_bytes) / bytes_per_second))

    try:
        samples = json.loads(job.invalid_samples or "[]")
    except (TypeError, json.JSONDecodeError):
        samples = []

    def _iso(value: datetime | None) -> str | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

    return {
        "id": job.id,
        "file_name": job.file_name,
        "status": job.status,
        "stage": job.stage,
        "progress_percent": round(percent, 2),
        "processed_bytes": job.processed_bytes,
        "total_bytes": job.total_bytes,
        "read_count": job.read_count,
        "imported_count": job.imported_count,
        "ignored_count": job.ignored_count,
        "invalid_count": job.invalid_count,
        "records_per_second": round(rate, 1),
        "eta_seconds": eta,
        "started_at": _iso(started),
        "finished_at": _iso(job.finished_at),
        "duration_seconds": round(job.duration_seconds, 2)
        if job.duration_seconds is not None
        else None,
        "error_message": job.error_message,
        "invalid_samples": samples,
        "logs_in_database": table_count("logs"),
    }


class ImportManager:
    """Coordena uma importação por processo, com progresso consultável."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._job_id: int | None = None

    def start(
        self, force: bool = False, reset: bool = False, path: Path | None = None
    ) -> dict[str, Any]:
        source = (path or SOURCE_FILE).resolve()
        if not source.exists():
            raise FileNotFoundError(f"arquivo de origem não encontrado: {source}")

        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise ImportInProgress("já existe uma importação em andamento")

            file_hash = hash_file(source)
            if not force and not reset:
                previous = get_last_completed_job(file_hash)
                if previous is not None and table_count("logs") > 0:
                    return {
                        "started": False,
                        "reason": "already_imported",
                        "job": serialize_job(previous),
                    }

            job_id = create_job(source, file_hash, reset=reset)
            self._job_id = job_id
            self._thread = threading.Thread(
                target=self._worker,
                args=(job_id, source, force, reset),
                name=f"import-job-{job_id}",
                daemon=True,
            )
            self._thread.start()
            return {
                "started": True,
                "reason": None,
                "job": serialize_job(get_job(job_id)),
            }

    def _worker(self, job_id: int, path: Path, force: bool, reset: bool) -> None:
        try:
            run_import(job_id, path, force=force, reset=reset)
        except Exception:  # noqa: BLE001 - o erro já foi persistido no job
            pass
        finally:
            clear_all_caches()

    def status(self) -> dict[str, Any]:
        with self._lock:
            job_id = self._job_id
            running = self._thread is not None and self._thread.is_alive()
        job = get_job(job_id) if job_id is not None else get_job(None)
        if job is None:
            job = get_job(None)
        payload = serialize_job(job)
        if running:
            payload["status"] = payload.get("status") or "running"
        return payload


import_manager = ImportManager()


def _cli_progress(progress: dict[str, Any]) -> None:
    total = progress.get("total_bytes") or 1
    percent = min(100.0, progress.get("processed_bytes", 0) / total * 100)
    print(
        f"\r{percent:5.1f}% | lidos {progress['read_count']:,} | "
        f"importados {progress['imported_count']:,} | "
        f"ignorados {progress['ignored_count']:,} | "
        f"inválidos {progress['invalid_count']:,}",
        end="",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Importa o arquivo JSONL.gz para o SQLite.")
    parser.add_argument(
        "--file",
        type=Path,
        default=SOURCE_FILE,
        help="Caminho do arquivo .jsonl.gz",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Executa mesmo que o mesmo arquivo já tenha sido importado.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Apaga a tabela de logs antes de importar (reimportação completa).",
    )
    parser.add_argument(
        "--no-indexes",
        action="store_true",
        help="Não cria os índices analíticos ao final.",
    )
    parser.add_argument(
        "--rebuild-aggregates",
        action="store_true",
        help="Apenas recalcula as tabelas agregadas a partir dos logs existentes.",
    )
    args = parser.parse_args()

    if args.rebuild_aggregates:
        init_db(create_indexes=True)
        print("Recalculando agregados a partir da tabela logs...")
        counts = build_aggregates()
        for table, total in counts.items():
            print(f"  {table}: {total:,} linhas")
        clear_all_caches()
        return

    path = args.file.resolve()
    if not path.exists():
        raise SystemExit(f"Arquivo não encontrado: {path}")

    init_db(create_indexes=False)
    file_hash = hash_file(path)
    if not args.force and not args.reset:
        previous = get_last_completed_job(file_hash)
        if previous is not None and table_count("logs") > 0:
            print(f"Arquivo já importado no job #{previous.id} ({previous.file_name}).")
            print("Use --force ou --reset para reimportar.")
            return

    job_id = create_job(path, file_hash, reset=args.reset)
    print(
        f"Job #{job_id} | {path.name} | {path.stat().st_size / 1024 / 1024:.2f} MiB"
    )
    try:
        result = run_import(
            job_id,
            path,
            force=args.force,
            reset=args.reset,
            progress_callback=_cli_progress,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"\nFalha na importação: {exc}")
        raise SystemExit(1) from exc
    print(
        f"\nConcluído em {result['duration_seconds']:.1f}s | "
        f"lidos {result['read_count']:,} | importados {result['imported_count']:,} | "
        f"ignorados {result['ignored_count']:,} | inválidos {result['invalid_count']:,}"
    )
    if not args.no_indexes:
        ensure_analytical_indexes()


if __name__ == "__main__":
    main()
