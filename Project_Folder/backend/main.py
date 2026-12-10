from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes.workflows import router as workflows_router
from backend.llm.ollama import get_ollama_model, get_ollama_status

# Initialize FastAPI application
app = FastAPI(
    title="AI Agent Coordination & Decision Engine",
    description="Multi-Agent Enterprise Workflow Platform",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(workflows_router)

# Health check endpoint
@app.get("/health")
def health_check():
    ready, message = get_ollama_status()
    return {
        "status": "healthy",
        "message": message,
        "llm_provider": "ollama",
        "llm_model": get_ollama_model(),
        "llm_configured": ready,
    }

# Root endpoint
@app.get("/")
def home():
    return {
        "message": "Welcome to AI Agent Coordination & Decision Engine"
    }
