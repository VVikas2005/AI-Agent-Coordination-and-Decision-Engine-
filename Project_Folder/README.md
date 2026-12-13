# AI Agent Coordination & Decision Engine

A local multi-agent decision-support workspace. Planning, Research, and Analysis
agents independently review a submitted scenario. The Decision Agent considers
their findings, and the Response Generation Agent returns the final brief.

## Run locally

Prerequisites: Python 3.10 or later, Node.js, Ollama, MongoDB, and the
configured model. The default model is `qwen2.5:1.5b`; install it with
`ollama pull qwen2.5:1.5b` if it is not already available. MongoDB runs as a
local service on `mongodb://127.0.0.1:27017` by default.

From `Project_Folder/`, run the backend:

```powershell
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8765
```

In another terminal:

```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```

Open `http://localhost:5173/`. The backend API documentation is available at
`http://localhost:8765/docs`. If you change the backend port, update
`VITE_API_BASE_URL` in `frontend/.env` to match (it defaults to port `8765`).

Configure `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `MONGO_URI`, and `MONGO_DB_NAME`
in the backend process environment (or a `.env` file) to use a different
Ollama endpoint, model, or MongoDB database.

## Data storage

Every completed analysis is saved to MongoDB in the `agent_engine` database,
collection `scenario_runs`. Each document contains the run id, scenario, all
five agent outputs, the final recommendation, model name, duration, timestamp,
and the ids of any earlier runs used as memory. Recent runs are available at
`GET /api/runs` and one run at `GET /api/runs/{run_id}`. The API returns `503`
if MongoDB is unavailable.

## Memory and history

The backend keeps simple long-term memory. Before a new analysis, it looks at
recent stored runs and selects up to three whose scenario shares at least two
meaningful keywords with the new scenario. Those runs are summarized and added
to the Planning, Research, Analysis, and Decision prompts as background only;
the current scenario always takes precedence. Each saved run records the ids it
reused in `memory_used`.

The React app shows a **Previous analyses** section with search, refresh, and
click-to-open behavior. Selecting a run reloads its full result, including all
five agent outputs, into the decision brief panel.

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
