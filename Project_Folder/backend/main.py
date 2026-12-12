from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes.scenarios import router as scenarios_router

app = FastAPI(
    title="AI Agent Coordination & Decision Engine",
    description="Multi-Agent Enterprise Workflow Platform",
    version="1.0.0",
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
    return {
        "status": "healthy",
        "message": "AI Agent Coordination Engine is running",
    }


@app.get("/")
def home() -> dict[str, str]:
    return {"message": "Welcome to AI Agent Coordination & Decision Engine"}
