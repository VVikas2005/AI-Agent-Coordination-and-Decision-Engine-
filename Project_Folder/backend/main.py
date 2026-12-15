<<<<<<< HEAD
import os
=======
>>>>>>> Memory-&-Database-Developer
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
<<<<<<< HEAD
from pymongo import MongoClient
=======
from dotenv import load_dotenv

load_dotenv()
>>>>>>> Memory-&-Database-Developer

from backend.api.routes.admin import router as admin_router
from backend.api.routes.auth import router as auth_router
from backend.api.routes.scenarios import router as scenarios_router
from backend.database import initialize_database
<<<<<<< HEAD
=======
from database import mongo, postgre
>>>>>>> Memory-&-Database-Developer


@asynccontextmanager
async def lifespan(app: FastAPI):
<<<<<<< HEAD
    mongo_uri = os.getenv("MONGODB_URI") or "mongodb://127.0.0.1:27017"
    database_name = os.getenv("MONGODB_DATABASE", "ai_decision_engine")
    client = MongoClient(mongo_uri)
    try:
        client.admin.command("ping")
        database = client[database_name]
        initialize_database(database)
=======
    client = mongo.get_client()
    try:
        if not mongo.ping():
            raise RuntimeError("MongoDB is unavailable; check MONGODB_URI.")
        database = mongo.get_database()
        initialize_database(database)
        mongo.init_collections()
        if postgre.is_enabled():
            if not postgre.ping():
                raise RuntimeError("PostgreSQL is unavailable; check POSTGRES_* settings.")
            postgre.init_schema()
>>>>>>> Memory-&-Database-Developer
        app.state.mongo_client = client
        app.state.database = database
        yield
    finally:
<<<<<<< HEAD
        client.close()
=======
        mongo.close_client()
        postgre.close_pool()
>>>>>>> Memory-&-Database-Developer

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
app.include_router(auth_router)
app.include_router(admin_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {
        "status": "healthy",
        "message": "AI Agent Coordination Engine is running",
    }


@app.get("/")
def home() -> dict[str, str]:
    return {"message": "Welcome to AI Agent Coordination & Decision Engine"}
