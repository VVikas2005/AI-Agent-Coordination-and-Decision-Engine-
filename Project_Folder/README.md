# AI Agent Coordination & Decision Engine

A prototype that uses a local Ollama model to coordinate planning, research,
analysis, and decision stages. The workflow uses one local model call, has no
live web/company-data access, and does not persist requests.

## Run locally

1. Install Ollama from <https://ollama.com/download> and start it.
2. Download the model once:

```powershell
ollama pull qwen2.5:3b
```

3. Install backend requirements:

```powershell
.\backend\venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

4. Start the backend from this directory:

```powershell
.\backend\venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

5. In another terminal, start the frontend:

```powershell
Set-Location frontend
npm run dev
```

Open the frontend URL printed by Vite. The API's interactive documentation is
at `http://127.0.0.1:8000/docs`.

Ollama runs the selected model on your computer without an API key or per-token
API charge. The initial model download requires internet and disk space.
Requests go only to the local Ollama service. The research stage does not search
the web or your enterprise systems; it reports this evidence limitation rather
than presenting unverified model knowledge as completed research.

## Test

Run backend unit tests from this directory:

```powershell
.\backend\venv\Scripts\python.exe -m unittest discover -s tests -v
```

Run frontend checks from `frontend/`:

```powershell
npm run lint
npm run build
```

## Project structure

- `backend/` — FastAPI API, agent prompts, local Ollama provider, and workflow orchestration.
- `frontend/` — React + Vite interface for submitting requests and viewing results.
- `database/` — planned database models and scripts.
- `tests/` — unit, integration, and end-to-end test suites.
- `docs/` — API and project documentation.
- `tools/` — planned enterprise tool integrations.

See [`docs/workflow-api.md`](docs/workflow-api.md) for the current API contract.
Never commit `.env` files.
