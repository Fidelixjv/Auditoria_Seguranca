"""Testes de validação do importador, deduplicação e privacidade."""

from __future__ import annotations

import copy
import json

import pytest

from app.services.log_processor import (
    create_job,
    get_job,
    get_last_completed_job,
    run_import,
    transform_record,
)
from app.database.connection import table_count
from app.utils.privacy import hash_file, ip_key, mask_ip, record_hash
from app.utils.time_utils import to_epoch_ms
from tests.fixture_data import INVALID_LINES as FIXTURE_INVALID_LINES
from tests.fixture_data import RECORDS


def _raw() -> bytes:
    return b'{"fixture": true}'


def test_transform_record_normaliza_timestamp_e_deriva_agregados():
    record = copy.deepcopy(RECORDS[0])
    values = transform_record(record, 1, _raw())

    # Ordem definida em INSERT_SQL / transform_record.
    assert values[0] == to_epoch_ms(record["timestamp"])
    assert values[1] == "2026-01-01T10:00:00.100Z"
    assert values[2] == "2026-01-01T10:00"
    assert values[3] == "2026-01-01T10"
    assert values[4] == "INFO"
    assert values[11] == "10.0.0.4"
    assert values[12] == "10.0.0.xxx"
    assert values[13] == ip_key("10.0.0.4")


@pytest.mark.parametrize(
    "mutation",
    [
        lambda record: record.pop("service"),
        lambda record: record.update(level="BANANA"),
        lambda record: record.update(status="200"),
        lambda record: record.update(status=True),
        lambda record: record.update(status=99),
        lambda record: record.update(duration_ms=-1),
        lambda record: record.update(duration_ms=3_600_001),
        lambda record: record.update(order_value=-1),
        lambda record: record.update(order_id=123),
        lambda record: record.update(parent_span_id=42),
        lambda record: record.update(timestamp="não-é-data"),
    ],
)
def test_transform_record_rejeita_registros_invalidos(mutation):
    record = copy.deepcopy(RECORDS[0])
    mutation(record)
    with pytest.raises(ValueError):
        transform_record(record, 7, _raw())


def test_transform_record_rejeita_json_que_nao_e_objeto():
    with pytest.raises(ValueError):
        transform_record([1, 2, 3], 1, _raw())


def test_importacao_e_idempotente_por_hash_de_linha(imported, fixture_file):
    from app.utils.cache import clear_all_caches

    before = table_count("logs")
    assert before == len(RECORDS)

    job_id = create_job(fixture_file, hash_file(fixture_file), reset=False)
    result = run_import(job_id, fixture_file, reset=False)
    clear_all_caches()

    assert result["read_count"] == len(RECORDS) + len(FIXTURE_INVALID_LINES) + 1
    assert result["imported_count"] == 0
    assert result["ignored_count"] == len(RECORDS) + 1
    assert result["invalid_count"] == len(FIXTURE_INVALID_LINES)
    assert table_count("logs") == before


def test_job_concluido_e_recuperado_pelo_hash_do_arquivo(imported, fixture_file):
    job = get_last_completed_job(hash_file(fixture_file))
    assert job is not None
    assert job.id >= imported["job_id"]
    assert job.status == "completed"
    assert job.file_hash == hash_file(fixture_file)


def test_linhas_invalidas_sao_amostradas_sem_interromper(imported):
    job = get_job(imported["job_id"])
    samples = json.loads(job.invalid_samples)
    assert job.invalid_count == len(FIXTURE_INVALID_LINES)
    assert len(samples) == len(FIXTURE_INVALID_LINES)
    assert all(sample["line"] > 0 for sample in samples)


def test_mascaramento_de_ip_preserva_rede_e_oculta_host():
    assert mask_ip("10.0.0.1") == "10.0.0.xxx"
    assert mask_ip("2001:db8::1") == "2001:db8:0:0:xxxx"
    assert mask_ip("") == "desconhecido"


def test_ip_key_e_estavel_pseudonima_e_nao_revela_o_ip():
    key = ip_key("10.0.0.1")
    assert key == ip_key("10.0.0.1")
    assert key != ip_key("10.0.0.2")
    assert len(key) == 12
    assert "10.0.0.1" not in key
    assert key != "10.0.0.1"


def test_record_hash_detecta_linhas_iguais_e_diferentes():
    assert record_hash(b'{"a":1}') == record_hash(b'  {"a":1}  ')
    assert record_hash(b'{"a":1}') != record_hash(b'{"a":2}')


def test_hash_do_arquivo_e_estavel(fixture_file):
    assert hash_file(fixture_file) == hash_file(fixture_file)
    assert len(hash_file(fixture_file)) == 64
