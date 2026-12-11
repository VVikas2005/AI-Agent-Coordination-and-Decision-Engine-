# AI Agent Coordination & Decision Engine

A prototype that uses Anthropic Claude by default to coordinate planning,
research, analysis, and decision stages. Ollama is also supported. The workflow
uses one model call, has no live web/company-data access, and does not persist
requests.

## Run locally

1. Create a local `.env` file from `.env.example` and set `ANTHROPIC_API_KEY`
   to your Anthropic API key. Do not commit the `.env` file.

```powershell
Copy-Item .env.example .env
```

2. To use Ollama instead, install it from <https://ollama.com/download>, start
   it, and download the local model:

```powershell
ollama pull qwen2.5:3b
```

Set `LLM_PROVIDER=ollama` in `.env` to select Ollama. With the default
`LLM_PROVIDER=anthropic`, the backend sends requests to Anthropic's Messages API.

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

Anthropic API usage may incur charges under your Anthropic account. Workflow
requests are sent from the backend to the configured provider. Ollama requests
stay local; Anthropic requests are sent to Anthropic. The research stage does
not search the web or your enterprise systems; it reports this evidence
limitation rather than presenting unverified model knowledge as completed
research.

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

- `backend/` — FastAPI API, agent prompts, Anthropic and Ollama providers, and workflow orchestration.
- `frontend/` — React + Vite interface for submitting requests and viewing results.
- `database/` — planned database models and scripts.
- `tests/` — unit, integration, and end-to-end test suites.
- `docs/` — API and project documentation.
- `tools/` — planned enterprise tool integrations.

See [`docs/workflow-api.md`](docs/workflow-api.md) for the current API contract.
Never commit `.env` files.
