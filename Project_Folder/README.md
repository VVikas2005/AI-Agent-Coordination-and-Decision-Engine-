# AI Agent Coordination & Decision Engine

A local multi-agent decision-support workspace. Planning, Research, and Analysis
agents independently review a submitted scenario. The Decision Agent considers
their findings, and the Response Generation Agent returns the final brief.

## Run locally

Prerequisites: Python 3.10 or later, Node.js, Ollama, and the configured model.
The default model is `qwen2.5:1.5b`; install it with `ollama pull qwen2.5:1.5b`
if it is not already available.

From `Project_Folder/`, run the backend:

```powershell
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```

Open `http://localhost:5173/`. The backend API documentation is available at
`http://localhost:8000/docs`.

Configure `OLLAMA_BASE_URL` and `OLLAMA_MODEL` in the backend process environment
to use a different local Ollama endpoint or model.

## Analyst roles

1. Planning Agent
2. Research Agent
3. Analysis Agent
4. Decision Agent
5. Response Generation Agent

The API returns each agent's output and the Response Generation Agent's final
recommendation. The Research Agent identifies evidence and information to
verify; external research tools are not currently connected.
