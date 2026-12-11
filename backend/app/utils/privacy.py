"""Privacidade: mascaramento de IP, chave pseudônima e hashes."""

from __future__ import annotations

import hashlib
import ipaddress
from pathlib import Path

from app.config import IP_HASH_SALT


def mask_ip(ip: str) -> str:
    """Mascara o host em IPv4/IPv6 sem expor o endereço completo."""
    if not ip:
        return "desconhecido"
    if ":" in ip:
        try:
            address = ipaddress.ip_address(ip)
        except ValueError:
            return "IPv6:xxxx"
        # Mantém apenas a rede (4 primeiros grupos) normalizada.
        groups = [format(int(group, 16), "x") for group in address.exploded.split(":")[:4]]
        return ":".join(groups) + ":xxxx"
    parts = ip.split(".")
    if len(parts) == 4:
        return ".".join(parts[:3] + ["xxx"])
    return "xxx"


def ip_key(ip: str) -> str:
    """Chave estável e pseudônima para correlacionar o mesmo IP sem expô-lo."""
    digest = hashlib.sha256(f"{IP_HASH_SALT}:{ip}".encode("utf-8")).hexdigest()
    return digest[:12]


def record_hash(raw_line: bytes) -> str:
    """Hash determinístico de uma linha para importação idempotente."""
    return hashlib.blake2b(raw_line.strip(), digest_size=16).hexdigest()


def hash_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file_obj:
        while True:
            chunk = file_obj.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()
