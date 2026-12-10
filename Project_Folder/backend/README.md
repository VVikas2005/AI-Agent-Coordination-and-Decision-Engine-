# Backend

The workflow calls the local Ollama API once to generate structured planning,
analysis, and decision-stage outputs. The default model is `qwen2.5:3b`. The
Research Agent reports evidence limitations; this project does not browse the
web or access company systems.

From `Project_Folder`, start the API with:

```powershell
.\backend\venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

Before starting, install Ollama and run `ollama pull qwen2.5:3b`. No API key is
needed. Optional local settings are in `../.env.example`.

Open `http://127.0.0.1:8000/docs` to try the endpoints. The workflow request and
response contract is documented in [`../docs/workflow-api.md`](../docs/workflow-api.md).

Run the backend unit tests from `Project_Folder`:

```powershell
.\backend\venv\Scripts\python.exe -m unittest discover -s tests -v
```
