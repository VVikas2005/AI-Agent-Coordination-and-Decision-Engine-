# AI Agent Coordination & Decision Engine

A local multi-agent decision-support workspace. The Planning, Research, and
Analysis agents process a submitted scenario in sequence and pass their
structured findings forward. The Decision Agent compares their alternatives,
and the Response Generation Agent returns a governance-aware final brief.
Users sign in, and decisions the AI flags for review wait for an administrator
before they are published. Every completed analysis is also stored as long-term
memory that later analyses can reuse.

## Run locally

Prerequisites: Python 3.10 or later, Node.js, MongoDB, Ollama, and the
configured model. The default model is `qwen2.5:1.5b`; install it with
`ollama pull qwen2.5:1.5b` if it is not already available. MongoDB runs as a
local service on `mongodb://127.0.0.1:27017` by default.

This workflow also uses `qwen3:8b` for the Research Agent and
`deepseek-r1:8b` for the Analysis Agent:

```powershell
ollama pull qwen3:8b
ollama pull deepseek-r1:8b
```

From `Project_Folder/`, start MongoDB and configure the backend environment:

```powershell
$env:MONGODB_URI="mongodb://127.0.0.1:27017"
$env:MONGODB_DATABASE="ai_decision_engine"
$env:ADMIN_USERNAME="Admin"
$env:ADMIN_PASSWORD="Admin@123"
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

The first startup creates the default admin if it does not exist. Change the
default password before using this beyond local development. User passwords
are stored as salted PBKDF2 hashes. New users sign up, then sign in.

In another terminal:

```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```

Open `http://localhost:5173/`. The backend API documentation is available at
`http://localhost:8000/docs`. If you use a different backend port (for example
`8765`), update `VITE_API_BASE_URL` in `frontend/.env` to match.

Configure `OLLAMA_BASE_URL` and `OLLAMA_MODEL` in the backend process
environment to use a different local Ollama endpoint or model. Set `MONGO_URI`,
`MONGO_DB_NAME`, and `MONGO_TIMEOUT_MS` (or `MONGODB_URI` / `MONGODB_DATABASE`)
to use a different MongoDB server or database.
The backend uses LangChain's `ChatOllama` integration for LLM requests; its
multi-agent workflow remains the existing five-role sequence.

## Accounts, review, and publishing

Users receive recommendations immediately when the Decision Agent does not
request review. Low confidence, missing critical facts, or potentially
high-impact or irreversible decisions are saved for administrator review. The
admin can approve the AI draft or publish a manual recommendation; users see
the result only after it is published.

The workflow requires at least three distinct options for decision scenarios,
checks that the Decision Agent compares the alternatives and supplies concrete
next steps, and uses scenario-specific evaluation criteria when the Planning
Agent does not provide them. Missing facts are deduplicated and paired with
their decision impact, verification action, owner to assign, and priority.
Selected-option risks, unresolved contradictions, critical gaps, agent errors,
and validation errors can force human approval. A pending recommendation is
marked conditional and is not described as implementation-ready.

Confidence is a qualitative assessment based on evidence completeness,
contradictions, verification limits, and decision risks; it is not a measured
accuracy score. The Research Agent cannot access external research services:
model-generated citations are discarded, supplied facts remain user-provided,
and internal memory is historical context rather than current evidence.

## Data storage

Every completed analysis is saved to MongoDB in the `agent_engine` database,
collection `scenario_runs`. Each document contains the run id, scenario, all
five agent outputs, the final recommendation, model name, duration, timestamp,
and the ids of any earlier runs used as memory. Recent runs are available at
`GET /api/runs` and one run at `GET /api/runs/{run_id}`. The API returns `503`
if MongoDB is unavailable.

Reviews and accounts are stored in the `ai_decision_engine` database in the
`scenario_reviews`, `users`, and `sessions` collections.

## Memory and history

The backend keeps simple long-term memory. Before a new analysis, it looks at
recent stored runs and selects up to three whose scenario shares at least two
meaningful keywords with the new scenario. Those runs are summarized and added
to the Planning, Research, Analysis, and Decision prompts as background only;
the current scenario always takes precedence. Each saved run records the ids it
reused in `memory_used`.

The Research Agent accesses this history through the read-only,
role-restricted `search_approved_decisions` tool. Calls validate scenario and
user scope and log their outcome and duration. This internal memory is
historical context only; live external research and business-action APIs are
not connected.

The React app shows a **Previous analyses** section with search, refresh, and
click-to-open behavior. Selecting a run reloads its full result, including all
five agent outputs, into the decision brief panel. The decision brief also
shows which earlier runs were used as memory.

History API:

- `GET /api/runs?limit=20&skip=0&q=supplier` lists run summaries; `q` searches
  scenarios and recommendations.
- `GET /api/runs/stats` returns `{"total_runs": n}`.
- `GET /api/runs/{run_id}` returns one stored run with all agent outputs.

## Analyst roles

1. Planning Agent
2. Research Agent
3. Analysis Agent
4. Decision Agent
5. Response Generation Agent

The API returns each agent's output and the Response Generation Agent's final
recommendation. The Research Agent identifies evidence and information to
verify; external research tools are not currently connected.

## Tests

Run the API workflow and governance regressions, including mocked business
scenarios in finance, banking, healthcare, e-commerce, supply chain, inventory,
manufacturing, marketing, IT operations, and human resources:

```powershell
python -m pytest backend/tests/test_scenario_analysis.py backend/tests/test_scenario_categories.py backend/tests/test_review_assessment.py backend/tests/test_governance_regressions.py backend/tests/test_ollama_client.py backend/tests/test_security.py -q
```

These mocked tests verify pipeline behavior and safeguards, not live-model
accuracy. External research and outcome-based accuracy evaluation remain
unavailable until connected sources and a labeled evaluation set are provided.
