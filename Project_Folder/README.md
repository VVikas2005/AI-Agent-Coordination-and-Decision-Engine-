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

## Backend checks

From `Project_Folder/`, with MongoDB running (tests that need it are skipped
otherwise):

```powershell
python -m pytest --ignore=tests/unit/test_tools.py --ignore=backend/tests/test_memory_bridge.py
```

The two ignored files import modules that are not part of this project.

## Frontend checks

From `frontend/`:

```powershell
npm install
npm test        # Vitest + Testing Library (the backend is stubbed)
npm run lint
npm run build
```

## Accounts, review, and publishing

Users receive recommendations immediately when the Decision Agent does not
request review. Low confidence, missing critical facts, or potentially
high-impact or irreversible decisions are saved for administrator review.
Users see a recommendation only while its status is `published`.

| Status | Allowed actions (resulting status) |
| --- | --- |
| `pending_review` | `approve_ai`, `edit_approve`, `manual` (published); `approve` (approved); `reject` (rejected); `request_clarification` (needs_clarification) |
| `needs_clarification` | owner answers (pending_review); `approve_ai`, `edit_approve`, `manual`, `approve`, `reject` |
| `approved` (held back) | `publish` (published); `reject` (rejected); `reopen` (pending_review) |
| `rejected`, `published` | `reopen` (pending_review) |

`reject`, `request_clarification` and `reopen` require a `reason`. Every action
and comment is appended to the audit log, and every status change stores a
version of the recommendation and evidence.

Administrator API (`require_admin`):

- `POST /api/admin/reviews/{id}/actions` with `{action, recommendation?, reason?,
  expected_version?}`. The older `/publish` path still works.
- `GET /api/admin/reviews?status=&q=&reviewer=`, `GET /api/admin/reviews/counts`
- `GET /api/admin/reviews/{id}/history`
- `POST /api/admin/reviews/{id}/comments` with `{body, shared}`

Owner API: `GET /api/scenarios/{id}/review` and
`POST /api/scenarios/{id}/clarification` with `{response}`.

Changed in Stage 11: user-visible results now report `published` (previously
`approved`). `approved` means signed off but not yet visible. Older records need
no migration.

## Data storage

Every completed analysis is saved to MongoDB in the configured database
(default `ai_decision_engine`), collection `scenario_runs`. Each document contains the run id, scenario, all
five agent outputs, the final recommendation, model name, duration, timestamp,
and the ids of any earlier runs used as memory. Recent runs are available at
`GET /api/runs` and one run at `GET /api/runs/{run_id}`. The API returns `503`
if MongoDB is unavailable.

Reviews and accounts are stored in the same database in the
`scenario_reviews`, `users`, and `sessions` collections. If MongoDB is not
running when the API starts, requests return `503` until it is; no restart is
needed.

## Memory and history

The backend keeps simple long-term memory. Before a new analysis, it looks at
recent stored runs and selects up to three whose scenario shares at least two
meaningful keywords with the new scenario. Those runs are summarized and added
to the Planning, Research, Analysis, and Decision prompts as background only;
the current scenario always takes precedence. Each saved run records the ids it
reused in `memory_used`.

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
