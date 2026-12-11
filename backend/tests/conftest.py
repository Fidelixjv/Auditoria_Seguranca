"""Fixtures compartilhadas dos testes do backend.

O banco de testes é criado em um diretório temporário e alimentado por um
arquivo gzip pequeno, com valores conhecidos. Assim os testes validam o
pipeline completo (importação streaming -> agregação -> API) sem depender
do dataset real de 2 milhões de registros.
"""

from __future__ import annotations

import gzip
import math
import os
import shutil
import tempfile
from pathlib import Path

import pytest

from tests.fixture_data import INVALID_LINES, RECORDS, serialize

TEMP_DIR = Path(tempfile.mkdtemp(prefix="audit-dashboard-tests-"))

# Precisa ser definido antes de qualquer import de app.*
os.environ["DATABASE_PATH"] = str(TEMP_DIR / "audit_test.db")
os.environ["SOURCE_FILE"] = str(TEMP_DIR / "fixture.jsonl.gz")
os.environ["IP_HASH_SALT"] = "test-salt"
os.environ["IMPORT_BATCH_SIZE"] = "2"


@pytest.fixture(scope="session")
def fixture_file() -> Path:
    path = Path(os.environ["SOURCE_FILE"])
    lines = [serialize(record) for record in RECORDS]
    lines.extend(INVALID_LINES)
    lines.append(serialize(RECORDS[0]))  # duplicata exata: deve ser ignorada
    with gzip.open(path, "wb") as handle:
        for line in lines:
            handle.write(line + b"\n")
    return path


@pytest.fixture(scope="session")
def expected() -> dict:
    durations = sorted(record["duration_ms"] for record in RECORDS)
    total = len(RECORDS)
    http_errors = [record for record in RECORDS if record["status"] >= 400]
    per_service: dict[str, dict] = {}
    for record in RECORDS:
        stats = per_service.setdefault(
            record["service"],
            {"count": 0, "errors": 0, "server_errors": 0, "durations": []},
        )
        stats["count"] += 1
        stats["durations"].append(record["duration_ms"])
        if record["status"] >= 400:
            stats["errors"] += 1
        if record["status"] >= 500:
            stats["server_errors"] += 1
    for stats in per_service.values():
        stats["avg"] = round(sum(stats["durations"]) / stats["count"], 2)
        ordered = sorted(stats["durations"])
        rank = max(0, math.ceil(stats["count"] * 0.95) - 1)
        stats["p95"] = ordered[rank]
        stats["max"] = max(stats["durations"])
    return {
        "total": total,
        "info": sum(record["level"] == "INFO" for record in RECORDS),
        "warn": sum(record["level"] == "WARN" for record in RECORDS),
        "error": sum(record["level"] == "ERROR" for record in RECORDS),
        "http_errors": len(http_errors),
        "server_errors": sum(record["status"] >= 500 for record in RECORDS),
        "avg": round(sum(durations) / total, 2),
        "p95": durations[max(0, math.ceil(total * 0.95) - 1)],
        "services": per_service,
        "period_start": "2026-01-01T10:00:00.100Z",
        "period_end": "2026-01-01T10:05:30.000Z",
    }


@pytest.fixture(scope="session")
def imported(fixture_file, expected):
    from app.database.connection import init_db
    from app.services.log_processor import create_job, run_import
    from app.utils.privacy import hash_file

    init_db(create_indexes=True)
    job_id = create_job(fixture_file, hash_file(fixture_file), reset=True)
    result = run_import(job_id, fixture_file, reset=True)
    assert result["imported_count"] == expected["total"]
    assert result["ignored_count"] == 1
    assert result["invalid_count"] == len(INVALID_LINES)
    yield {"job_id": job_id, "result": result, "file": fixture_file}
    shutil.rmtree(TEMP_DIR, ignore_errors=True)


@pytest.fixture()
def client(imported):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.utils.cache import clear_all_caches

    clear_all_caches()
    with TestClient(app) as test_client:
        yield test_client
