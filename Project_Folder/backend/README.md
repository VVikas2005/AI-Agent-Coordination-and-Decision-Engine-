# Backend

The FastAPI backend runs five Ollama-powered agents. Planning, Research, and
Analysis review the scenario in sequence and pass structured outputs forward;
Decision compares their findings and Response Generation produces the final
user-facing report. User
accounts, administrator review, and long-term memory are stored in MongoDB.

## Local setup

From `Project_Folder/`, make sure MongoDB and Ollama are running and the
configured model is available. The default is `qwen2.5:1.5b`; install it with
`ollama pull qwen2.5:1.5b` if needed.
The specialized model setup also requires:

```powershell
ollama pull qwen3:8b
ollama pull deepseek-r1:8b
```

The Research Agent uses `qwen3:8b`, the Analysis Agent uses `deepseek-r1:8b`,
and the remaining agents use `OLLAMA_MODEL` (default `qwen2.5:1.5b`).

Set `MONGODB_URI` (default `mongodb://127.0.0.1:27017`) and
`MONGODB_DATABASE` (default `ai_decision_engine`). On first startup, the API
creates the default admin account `Admin` / `Admin@123` unless overridden
with `ADMIN_USERNAME` and `ADMIN_PASSWORD`. Change the default password before
using this outside local development.

Long-term memory and the run history use `MONGO_URI` / `MONGO_DB_NAME`
(default `mongodb://127.0.0.1:27017` / `agent_engine`); `MONGODB_URI` and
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
LLM requests use LangChain's `ChatOllama` integration while preserving the
existing five-role workflow and response validation.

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

Before analyzing, the route selects the Research Agent's
`search_approved_decisions` tool to load up to three recent runs that share at
least two meaningful keywords with the new scenario. The search is scoped to
the signed-in user and returns approved history only. Its scenario and
recommendation summaries are added to the Planning, Research, Analysis, and
Decision prompts as reference context. The saved document records those ids in
`memory_used`. A memory lookup failure is logged and does not block analysis.

The Research Agent's internal `search_approved_decisions` tool is the current
tool integration: the role-scoped registry validates the request, searches only
the signed-in user's approved history, and records the result and duration in
the application log. It is read-only and its results are historical context,
not live evidence. External research services and business-action APIs are not
connected; agents must not claim to have used them.

The workflow roles are Planning, Research, Analysis, Decision, and Response
Generation. The Research Agent identifies facts and information to verify
from the supplied scenario and approved-history context; it does not access
external sources. Ollama errors are returned explicitly; the API does not
substitute a canned recommendation when the model is unavailable.

Decision scenarios require three distinct options, explicit comparison of
unselected options, and actionable next steps. The criteria are selected for
the scenario rather than fixed to one business template. Unsupported model
citations are not treated as retrieved sources; only scenario-derived facts
are carried as evidence. Root causes without evidence are labeled possible or
unconfirmed. Human review is enforced for material risks in the selected
option, critical missing information, contradictory evidence, and agent or
validation failures. A review-required draft is conditional and not
implementation-ready. Confidence is qualitative, and cannot claim measured
accuracy.

Run the focused workflow and governance suite from `Project_Folder/`:

```powershell
python -m pytest backend/tests/test_scenario_analysis.py backend/tests/test_scenario_categories.py backend/tests/test_review_assessment.py backend/tests/test_governance_regressions.py backend/tests/test_ollama_client.py backend/tests/test_security.py -q
```
