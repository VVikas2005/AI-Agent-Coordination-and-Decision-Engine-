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
from backend.database import connect_database
from db.mongo import StorageError, close_client, get_db_name, ping

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Use the same env/config as db.mongo so runs/reviews/auth land in one DB.
    mongo_uri = (
        os.getenv("MONGO_URI")
        or os.getenv("MONGODB_URI")
        or "mongodb://127.0.0.1:27017"
    )
    try:
        timeout_ms = int(os.getenv("MONGO_TIMEOUT_MS", "3000"))
    except ValueError:
        timeout_ms = 3000
    client = MongoClient(mongo_uri, serverSelectionTimeoutMS=timeout_ms)
    app.state.mongo_client = client
    app.state.database = None
    try:
        connect_database(app.state)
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

class ReportUnexpectedErrors:
    """Answer a crash with JSON from inside CORS.

    Without this the browser cannot read the 500 response and the interface
    reports that the backend is not running. Plain ASGI, so streaming
    responses pass through untouched.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def track(message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, track)
        except Exception:
            if started:
                raise
            logger.exception("Unhandled error: %s %s", scope["method"], scope["path"])
            response = JSONResponse(
                status_code=500,
                content={"detail": "The server hit an unexpected error. Try again."},
            )
            await response(scope, receive, send)


app.add_middleware(ReportUnexpectedErrors)
# Added last, so it wraps the handler above.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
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
