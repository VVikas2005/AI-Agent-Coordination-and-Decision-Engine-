# Backend

The FastAPI backend runs five Ollama-powered agents. Planning, Research, and
Analysis independently review the scenario; Decision considers their outputs,
and Response Generation produces the final user-facing recommendation.

## Local setup

From `Project_Folder/`, make sure Ollama is running and the configured model is
available. The default is `qwen2.5:1.5b`; install it with
`ollama pull qwen2.5:1.5b` if needed.

Start the API:

```powershell
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8765
```

Set `OLLAMA_BASE_URL` to override the default `http://127.0.0.1:11434`, or set
`OLLAMA_MODEL` to use another locally installed Ollama model.

## Scenario API

- `GET /health` checks that the API is responding and reports MongoDB status.
- `GET /api/agents` returns the five agent profiles.
- `POST /api/scenarios/analyze` accepts `{"scenario": "..."}`, returns each
  agent's output plus the final response, and stores the run in MongoDB.
- `GET /api/runs?limit=20&skip=0&q=supplier` lists recent stored runs
  (summaries), optionally filtered by scenario/recommendation text.
- `GET /api/runs/stats` returns the total number of stored runs.
- `GET /api/runs/{run_id}` returns one stored run with all agent outputs.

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
