import logging
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes.scenarios import router as scenarios_router
from db.mongo import StorageError, close_client, get_db_name, ping
from db.repository import scenario_runs

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        scenario_runs.ensure_indexes()
        logger.info("MongoDB ready (database=%s)", get_db_name())
    except StorageError as error:
        logger.warning("MongoDB unavailable at startup: %s", error)
    yield
    close_client()


app = FastAPI(
    title="AI Agent Coordination & Decision Engine",
    description="Multi-Agent Enterprise Workflow Platform",
    version="1.0.0",
    lifespan=lifespan,
)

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
