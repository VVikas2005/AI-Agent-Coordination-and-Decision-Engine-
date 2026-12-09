from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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

# Health check endpoint
@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "message": "AI Agent Coordination Engine is running"
    }

# Root endpoint
@app.get("/")
def home():
    return {
        "message": "Welcome to AI Agent Coordination & Decision Engine"
    }
