"""Endpoints de importação do arquivo de logs."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.config import SOURCE_FILE
from app.schemas.dashboard_schema import ImportStartResponse, ImportStatus
from app.services.log_processor import ImportInProgress, import_manager

router = APIRouter(prefix="/api/import", tags=["import"])


class ImportRequest(BaseModel):
    force: bool = False
    reset: bool = False


@router.get("/status", response_model=ImportStatus)
def status() -> dict:
    return import_manager.status()


@router.post("/start", response_model=ImportStartResponse)
def start(payload: ImportRequest | None = None) -> dict:
    request = payload or ImportRequest()
    if not SOURCE_FILE.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Arquivo de origem não encontrado: {SOURCE_FILE.name}",
        )
    try:
        return import_manager.start(force=request.force, reset=request.reset)
    except ImportInProgress as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
