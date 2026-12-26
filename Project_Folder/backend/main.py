import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from backend.api.routes.admin import router as admin_router
from backend.api.routes.auth import router as auth_router
from backend.api.routes.scenarios import router as scenarios_router
from backend.database import initialize_database
from db.mongo import StorageError, close_client, get_db_name, ping
from db.repository import scenario_runs

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Use the same env/config as db.mongo so runs/reviews/auth land in one DB.
    mongo_uri = (
        os.getenv("MONGO_URI")
        or os.getenv("MONGODB_URI")
        or "mongodb://127.0.0.1:27017"
    )
    database_name = (
        os.getenv("MONGO_DB_NAME")
        or os.getenv("MONGODB_DB_NAME")
        or os.getenv("MONGODB_DATABASE")
        or "ai_decision_engine"
    )
    try:
        timeout_ms = int(os.getenv("MONGO_TIMEOUT_MS", "3000"))
    except ValueError:
        timeout_ms = 3000
    client = MongoClient(mongo_uri, serverSelectionTimeoutMS=timeout_ms)
    app.state.mongo_client = client
    app.state.database = None
    try:
        try:
            client.admin.command("ping")
            database = client[database_name]
            initialize_database(database)
            app.state.database = database
        except PyMongoError as error:
            logger.warning("MongoDB unavailable at startup: %s", error)
        try:
            scenario_runs.ensure_indexes()
            logger.info("Long-term memory ready (database=%s)", get_db_name())
        except StorageError as error:
            logger.warning(
                "Long-term memory storage unavailable at startup: %s",
                error,
            )
        yield
    finally:
        client.close()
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


@app.get("/health")
def health_check() -> dict[str, str]:
    mongo_connected = ping()
    return {
        "status": "healthy" if mongo_connected else "degraded",
        "message": "AI Agent Coordination Engine is running",
        "mongodb": "connected" if mongo_connected else "unavailable",
        "database": get_db_name(),
    }


@app.get("/")
def home() -> dict[str, str]:
    return {"message": "Welcome to AI Agent Coordination & Decision Engine"}
