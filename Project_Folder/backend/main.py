import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
if _ENV_PATH.exists():
    load_dotenv(_ENV_PATH)
else:
    load_dotenv()

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from backend.api.routes.admin import router as admin_router
from backend.api.routes.auth import router as auth_router
from backend.api.routes.scenarios import ollama_client, router as scenarios_router
from backend.database import ensure_app_database
from db.mongo import (
    StorageError,
    check_connection,
    close_client,
    get_db_name,
    is_production,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.database = None
    app.state.memory_ready = False
    app.state.mongo_error = None
    try:
        try:
            ensure_app_database(app.state)
            logger.info(
                "MongoDB connected and initialized (database=%s, long_term_memory=ready)",
                get_db_name(),
            )
        except (StorageError, PyMongoError) as error:
            app.state.mongo_error = str(error)
            logger.error(
                "MongoDB unavailable at startup (database=%s): %s",
                get_db_name(),
                error,
            )

        ollama_issue = ollama_client.configuration_issue()
        if ollama_issue:
            logger.warning("AI inference configuration warning: %s", ollama_issue)
        else:
            logger.info(
                "Ollama client configured (model=%s, uses_localhost=%s, auth_header=%s)",
                ollama_client.model,
                ollama_client.uses_localhost(),
                bool(ollama_client.api_key),
            )
        yield
    finally:
        close_client()


app = FastAPI(
    title="AI Agent Coordination & Decision Engine",
    description="Multi-Agent Enterprise Workflow Platform",
    version="1.0.0",
    lifespan=lifespan,
)


def _cors_origins() -> list[str]:
    origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
    configured = [
        origin.strip().rstrip("/")
        for origin in os.getenv("CORS_ORIGINS", "").split(",")
        if origin.strip()
    ]
    return list(dict.fromkeys(origins + configured))


# Cloudflare Pages preview/production domains are allowed via allow_origin_regex;
# add custom frontend domains with CORS_ORIGINS (comma-separated).
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_origin_regex=r"https://.*\.pages\.dev$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(scenarios_router)
app.include_router(auth_router)
app.include_router(admin_router)


@app.exception_handler(PyMongoError)
def handle_pymongo_error(_request: Request, error: PyMongoError) -> JSONResponse:
    logger.warning("MongoDB request failed: %s", error)
    return JSONResponse(
        status_code=503,
        content={"detail": "Database is unavailable."},
    )


@app.exception_handler(StorageError)
def handle_storage_error(_request: Request, error: StorageError) -> JSONResponse:
    logger.warning("Storage request failed: %s", error)
    return JSONResponse(
        status_code=503,
        content={"detail": f"MongoDB is unavailable: {error}"},
    )


@app.api_route("/health", methods=["GET", "HEAD"])
def health_check(request: Request) -> JSONResponse:
    mongo_connected, mongo_error = check_connection()
    if mongo_connected and not getattr(request.app.state, "memory_ready", False):
        try:
            ensure_app_database(request.app.state)
        except (StorageError, PyMongoError) as error:
            mongo_connected = False
            mongo_error = str(error)

    memory_ready = bool(mongo_connected and getattr(request.app.state, "memory_ready", False))
    status_code = 200 if memory_ready else 503
    payload: dict[str, object] = {
        "status": "healthy" if memory_ready else "unhealthy",
        "message": "AI Agent Coordination Engine is running",
        "environment": "production" if is_production() else "development",
        "mongodb": "connected" if mongo_connected else "unavailable",
        "database": get_db_name(),
        "memory_ready": memory_ready,
        "ai": ollama_client.public_status(),
    }
    if not mongo_connected and mongo_error:
        payload["error"] = mongo_error
    return JSONResponse(status_code=status_code, content=payload)


@app.api_route("/", methods=["GET", "HEAD"])
def home() -> dict[str, str]:
    return {"message": "Welcome to AI Agent Coordination & Decision Engine"}
