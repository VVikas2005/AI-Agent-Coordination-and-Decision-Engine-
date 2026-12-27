# Backend

The FastAPI backend runs five Ollama-powered agents. Planning, Research, and
Analysis independently review the scenario; Decision considers their outputs,
and Response Generation produces the final user-facing recommendation. User
accounts, administrator review, and long-term memory are stored in MongoDB.

## Local setup

From `Project_Folder/`, make sure MongoDB and Ollama are running and the
configured model is available. The default is `qwen2.5:1.5b`; install it with
`ollama pull qwen2.5:1.5b` if needed.

Set `MONGODB_URI` (default `mongodb://127.0.0.1:27017`) and
`MONGODB_DATABASE` (default `ai_decision_engine`). On first startup, the API
creates the default admin account `Admin` / `Admin@123` unless overridden
with `ADMIN_USERNAME` and `ADMIN_PASSWORD`. Change the default password before
using this outside local development.

Long-term memory and the run history use `MONGO_URI` / `MONGO_DB_NAME`
(default `mongodb://127.0.0.1:27017` / `ai_decision_engine`); `MONGODB_URI` and
`MONGODB_DB_NAME` are accepted as aliases.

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

- `GET /health` checks that the API is responding and reports MongoDB status.
- `GET /api/agents` returns the five agent profiles.
- `POST /api/auth/signup` creates a user account; passwords are salted and hashed.
- `POST /api/auth/login` starts a session; send its bearer token to protected APIs.
- `POST /api/scenarios/analyze` requires a user session. Scenarios needing
  review are withheld from the user until an admin publishes a recommendation.
- `GET /api/scenarios/{scenario_id}` returns the signed-in user's submitted
  scenario, refreshing its status while it waits for review.
- `GET /api/admin/reviews` lists pending reviews for administrators.
- `POST /api/admin/reviews/{id}/publish` approves the AI draft or publishes a
  manually written recommendation.
- `GET /api/runs?limit=20&skip=0&q=supplier` lists recent stored runs
  (summaries), optionally filtered by scenario/recommendation text.
- `GET /api/runs/stats` returns the total number of stored runs.
- `GET /api/runs/{run_id}` returns one stored run with all agent outputs.

## Execution progress (Stage 9)

Each analysis is recorded in the `workflow_executions` collection: status,
attempts, events and intermediate outputs. Retention is unlimited.

- `GET /api/scenarios/progress/{id}` returns the state by request id or run id.
- `GET /api/scenarios/progress/{id}/stream` is a Server-Sent Events stream of
  the same state, sent whenever it changes. It closes after 25 seconds and
  the client reconnects.
- `GET /api/scenarios/executions?limit=20&skip=0` lists your executions,
  including failed and interrupted ones.

Intermediate outputs are returned only once the run is approved and was not
replaced manually. A running execution refreshes a heartbeat every 5 seconds;
after 30 seconds without one it is marked `interrupted`. Interrupted analyses
are not resumed automatically. Behind a proxy, disable response buffering for
the stream.

Before analyzing, the route calls `scenario_runs.find_relevant_runs()` to load
up to three recent runs that share at least two meaningful keywords with the
new scenario. Their scenario and recommendation summaries are added to the
Planning, Research, Analysis, and Decision prompts as reference context. The
saved document records those ids in `memory_used`. A memory lookup failure is
logged and does not block the analysis.

The workflow roles are Planning, Research, Analysis, Decision, and Response
Generation. The Research Agent currently identifies facts and information to
verify from the supplied scenario; it does not access external sources. Ollama
errors are returned explicitly; the API does not substitute a canned
recommendation when the model is unavailable.
