# Workflow API

## Setup

By default, the backend uses Anthropic Claude. Copy `.env.example` to `.env`
and set your Anthropic API key:

```powershell
Copy-Item .env.example .env
```

```dotenv
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=your-anthropic-api-key
ANTHROPIC_MODEL=claude-sonnet-4-6
```

Keep `.env` private and do not commit it. Anthropic requests are sent to the
hosted Messages API and may incur charges under your Anthropic account.

To use local Ollama instead, install it from <https://ollama.com/download>,
start it, and download the model:

```powershell
ollama pull qwen2.5:3b
```

```dotenv
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b
```

The backend restricts the configured Ollama URL to localhost.

From `Project_Folder`, start the API with:

```powershell
.\backend\venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

The interactive API documentation is available at `http://127.0.0.1:8000/docs`.

## `POST /api/workflows/run`

Request:

```json
{
  "request": "Reduce customer onboarding time from 10 days to 5 without hiring"
}
```

`request` must contain 1–2,000 non-whitespace characters. Successful responses
include a workflow ID, model name, recommendation, limitations, and the ordered
planning, research, analysis, and decision stages. These stages are generated
in a single model call, not separate model executions.

The Research Agent reports that no external sources or enterprise systems were
accessed; it does not present model knowledge as completed research. Verify
recommendations and claims before acting.

FastAPI returns HTTP 422 for invalid request bodies, HTTP 503 when the provider
is not configured or available, and HTTP 502 for other provider or response
format failures. There is no success-shaped mock fallback, and workflow
responses are not persisted.
