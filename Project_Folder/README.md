# AI Agent Coordination & Decision Engine

A local multi-agent decision-support workspace. Planning, Research, and Analysis
agents independently review a submitted scenario. The Decision Agent considers
their findings, and the Response Generation Agent returns the final brief.
Users sign in, and decisions the AI flags for review wait for an administrator
before they are published. Every completed analysis is also stored as long-term
memory that later analyses can reuse.

## Run locally

Prerequisites: Python 3.10 or later, Node.js, MongoDB, Ollama, and the
configured model. The default model is `qwen2.5:1.5b`; install it with
`ollama pull qwen2.5:1.5b` if it is not already available. MongoDB runs as a
local service on `mongodb://127.0.0.1:27017` by default.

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
You can optionally configure `PLANNING_MODEL`, `RESEARCH_MODEL`,
`ANALYSIS_MODEL`, `DECISION_MODEL`, and `RESPONSE_MODEL`. Each value falls back
to `OLLAMA_MODEL` when omitted. `OLLAMA_TEMPERATURE` controls generation
temperature (0.0-1.0). Use `ollama list` before starting; the API reports
`model_usage` and each agent's `model` in completed results. A request failure
is never reported as successful model usage.
The backend uses LangChain's `ChatOllama` integration for LLM requests; its
multi-agent workflow remains the existing five-role sequence.

## Accounts, review, and publishing

Users receive recommendations immediately when the Decision Agent does not
request review. Low confidence, missing critical facts, or potentially
high-impact or irreversible decisions are saved for administrator review. The
admin can approve the AI draft or publish a manual recommendation; users see
the result only after it is published.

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

## Decision-quality and governance

The five-agent pipeline now separates user facts, assumptions, unknowns,
retrieved memory, and unverified claims. It derives domain-neutral evaluation
criteria from the actual decision, preserves confirmed versus possible root
causes, generates direct, verification, staged, and hybrid alternatives,
deduplicates missing-information items, and carries upstream facts consistently
into the Decision and Response outputs. Human review is gated by material risk,
critical uncertainty, validation errors, and authorized-action requirements,
not merely by missing optional context.

The implementation now also carries structured root-cause hypotheses,
financial and operational impact, success metrics, rollback plans,
reassessment triggers, unresolved agent disagreements, and three-state human
review (`required`, `recommended`, or `not_required`) through Analysis,
Decision, and Response outputs. Historical approved runs are tagged as
historical references and cannot replace current scenario facts. The final
quality gate rejects or flags missing alternatives, missing implementation
actions, unsupported financial claims, contradictory approval states, and
unsupported confidence levels.

Run backend tests from `Project_Folder/`:

```powershell
python -m pytest backend/tests -q
```

Run frontend checks:

```powershell
cd frontend
npm run lint
npm run build
```
