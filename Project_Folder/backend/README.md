# Backend

The FastAPI backend serves an approval-aware scenario decision engine using
five agents and Ollama.

## Local setup

From `Project_Folder/`, make sure MongoDB and Ollama are available. The default
model is `qwen2.5:1.5b`
(`ollama pull qwen2.5:1.5b`).

Set `MONGODB_URI` (default `mongodb://127.0.0.1:27017`) and
`MONGODB_DATABASE` (default `ai_decision_engine`). On first startup, the API
creates the default admin account `Admin` / `Admin@123` unless overridden
with `ADMIN_USERNAME` and `ADMIN_PASSWORD`. Change the default password before
using this outside local development.

Install backend dependencies from `Project_Folder/`:

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -m pip install -r backend/requirements.txt
```

Start the API:

```powershell
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Set `OLLAMA_BASE_URL` to override the default `http://127.0.0.1:11434`, or set
`OLLAMA_MODEL` to use another locally installed Ollama model.
The backend loads `.env` from `Project_Folder`; see `.env.example` for all
supported settings.

## Scenario API

- `GET /health` checks that the API is responding.
- `GET /api/agents` returns the five agent profiles.
- `POST /api/auth/signup` creates a user account; passwords are salted and hashed.
- `POST /api/auth/login` starts a session; send its bearer token to protected APIs.
- `POST /api/scenarios/analyze` requires a user session. Scenarios needing
  review are withheld from the user until an admin publishes a recommendation.
- `GET /api/admin/reviews` lists pending reviews for administrators.
- `POST /api/admin/reviews/{id}/publish` approves the AI draft or publishes a
  manually written recommendation.

The agent roles are Planning, Research, Analysis, Decision, and Response
Generation. The Research Agent currently identifies facts and information to
verify from the supplied scenario; it does not access external sources. Ollama
errors are returned explicitly; the API does not substitute a canned
recommendation when the model is unavailable.
