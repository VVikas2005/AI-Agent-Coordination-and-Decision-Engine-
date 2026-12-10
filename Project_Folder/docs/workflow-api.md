# Local Ollama Workflow API

## Setup

Install Ollama from <https://ollama.com/download>, start the Ollama service,
then download the model:

```powershell
ollama pull qwen2.5:3b
```

No hosted API key is needed. The default local API is
`http://127.0.0.1:11434`. Optional configuration can be placed in a local
`.env` file copied from `.env.example`:

```dotenv
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b
```

The backend restricts the configured Ollama URL to localhost so workflow
requests are not sent to a remote API.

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
in a single local model call, not separate model executions.

The Research Agent reports that no external sources or enterprise systems were
accessed; it does not present model knowledge as completed research. Verify
recommendations and claims before acting.

FastAPI returns HTTP 422 for invalid request bodies, HTTP 503 when Ollama or the
requested model is unavailable, and HTTP 502 for other provider or response
format failures. There is no success-shaped mock fallback, and workflow
responses are not persisted.
