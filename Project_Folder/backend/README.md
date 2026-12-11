# Backend

The workflow calls Anthropic Claude once by default to generate structured
planning, analysis, and decision-stage outputs. Ollama is also supported. The
Research Agent reports evidence limitations; this project does not browse the
web or access company systems.

From `Project_Folder`, start the API with:

```powershell
.\backend\venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

Copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY` before starting (run
`Copy-Item .env.example .env` from `Project_Folder`).
To use Ollama instead, set `LLM_PROVIDER=ollama` in that file, then install
Ollama and run `ollama pull qwen2.5:3b`.

Open `http://127.0.0.1:8000/docs` to try the endpoints. The workflow request and
response contract is documented in [`../docs/workflow-api.md`](../docs/workflow-api.md).

Run the backend unit tests from `Project_Folder`:

```powershell
.\backend\venv\Scripts\python.exe -m unittest discover -s tests -v
```
