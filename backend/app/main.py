"""Aplicação FastAPI do Dashboard de Logs e Auditoria."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app import __version__
from app.config import CORS_ORIGINS, DB_PATH, ROOT_DIR, SOURCE_FILE
from app.database.connection import engine, init_db, table_count
from app.routes import audit, dashboard, imports, logs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("dashboard")

FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(create_indexes=True)
    logger.info("Banco pronto em %s", DB_PATH)
    yield


app = FastAPI(
    title="Dashboard de Logs e Auditoria",
    description=(
        "API para exploração dos logs de e-commerce, visualizações do dashboard "
        "e detecção investigativa de eventos suspeitos."
    ),
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(dashboard.router)
app.include_router(logs.router)
app.include_router(audit.router)
app.include_router(imports.router)


@app.exception_handler(Exception)
async def unhandled_exception(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Erro não tratado", exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Erro interno ao processar a solicitação."},
    )


@app.get("/api/health", tags=["health"])
def health() -> dict:
    database_ok = True
    error = None
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1")).scalar()
    except Exception as exc:  # noqa: BLE001
        database_ok = False
        error = str(exc)[:300]

    return {
        "status": "ok" if database_ok else "degraded",
        "version": __version__,
        "database": {
            "ok": database_ok,
            "path": str(DB_PATH),
            "error": error,
        },
        "source_file": {
            "name": SOURCE_FILE.name,
            "exists": SOURCE_FILE.exists(),
        },
        "logs_in_database": table_count("logs") if database_ok else 0,
    }


if FRONTEND_DIST.exists():
    app.mount(
        "/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend"
    )


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
