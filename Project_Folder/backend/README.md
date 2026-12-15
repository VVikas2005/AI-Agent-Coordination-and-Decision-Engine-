# Backend

The FastAPI backend runs five Ollama-powered agents. Planning, Research, and
Analysis independently review the scenario; Decision considers their outputs,
and Response Generation produces the final user-facing recommendation.

## Local setup

From `Project_Folder/`, make sure MongoDB and Ollama are running and the
configured model is available. The default is `qwen2.5:1.5b`; install it with
`ollama pull qwen2.5:1.5b` if needed.

Set `MONGODB_URI` (default `mongodb://127.0.0.1:27017`) and
`MONGODB_DATABASE` (default `ai_decision_engine`). On first startup, the API
creates the default admin account `Admin` / `Admin@123` unless overridden
with `ADMIN_USERNAME` and `ADMIN_PASSWORD`. Change the default password before
using this outside local development.

<<<<<<< HEAD
=======
PostgreSQL-backed workflow history is optional. Set `POSTGRES_ENABLED=true`
and configure the `POSTGRES_*` environment variables to store runs and agent
traces. Startup fails clearly if PostgreSQL is enabled but unavailable;
analysis can still proceed without PostgreSQL when it is disabled.

>>>>>>> Memory-&-Database-Developer
Install backend dependencies from `Project_Folder/`:

```powershell
python -m pip install -r backend/requirements.txt
```

Start the API:

```powershell
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Set `OLLAMA_BASE_URL` to override the default `http://127.0.0.1:11434`, or set
`OLLAMA_MODEL` to use another locally installed Ollama model.

## Scenario API

- `GET /health` checks that the API is responding.
- `GET /api/agents` returns the five agent profiles.
- `POST /api/auth/signup` creates a user account; passwords are salted and hashed.
- `POST /api/auth/login` starts a session; send its bearer token to protected APIs.
- `POST /api/scenarios/analyze` requires a user session. Scenarios needing
  review are withheld from the user until an admin publishes a recommendation.
<<<<<<< HEAD
=======
  Exact repeats reuse that user's stored result. Approved generic FAQs may be
  reused across users; personalized or high-risk scenarios are not shared.
- Routine, low-impact, policy-compliant scenarios are handled without review.
  Administrator review is reserved for unresolved critical ambiguity or
  consequential safety, fraud/security, legal, discrimination, substantial
  financial, or irreversible decisions.
- `GET /api/runs/{run_id}` returns that user's saved agent trace when
  PostgreSQL persistence is enabled.
>>>>>>> Memory-&-Database-Developer
- `GET /api/admin/reviews` lists pending reviews for administrators.
- `POST /api/admin/reviews/{id}/publish` approves the AI draft or publishes a
  manually written recommendation.

The workflow roles are Planning, Research, Analysis, Decision, and Response
Generation. The Research Agent currently identifies facts and information to
verify from the supplied scenario; it does not access external sources. Ollama
errors are returned explicitly; the API does not substitute a canned
recommendation when the model is unavailable.
