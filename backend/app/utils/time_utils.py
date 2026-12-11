"""Conversão e formatação de timestamps.

O arquivo original usa frações de segundo com 0 a 3 dígitos. Comparar essas
strings lexicograficamente é incorreto, por isso todo filtro/ordenação usa
ts_epoch_ms e a API devolve um ISO normalizado com exatamente 3 casas.
"""

from __future__ import annotations

from datetime import datetime, timezone


def parse_timestamp(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp ausente")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def to_epoch_ms(value: str) -> int:
    return int(parse_timestamp(value).timestamp() * 1000)


def iso_from_ms(epoch_ms: int | float | None) -> str | None:
    if epoch_ms is None:
        return None
    return datetime.fromtimestamp(float(epoch_ms) / 1000, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%f"
    )[:-3] + "Z"


def normalize_iso(value: str) -> str:
    return iso_from_ms(to_epoch_ms(value)) or ""


def minute_bucket_from_iso(value: str) -> str:
    return value[:16]


def hour_bucket_from_iso(value: str) -> str:
    return value[:13]


def parse_bound(value: str | None, end_of_day: bool = False) -> int | None:
    """Aceita ISO completo, 'YYYY-MM-DDTHH:MM' ou apenas 'YYYY-MM-DD'."""
    if not value:
        return None
    raw = value.strip()
    if len(raw) == 10:
        raw += "T23:59:59.999" if end_of_day else "T00:00:00.000"
    elif len(raw) == 16:
        raw += ":59.999" if end_of_day else ":00.000"
    return to_epoch_ms(raw)


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
