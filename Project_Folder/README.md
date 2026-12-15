# AI Agent Coordination & Decision Engine

A local multi-agent decision-support workspace. Planning, Research, and Analysis
agents independently review a submitted scenario. The Decision Agent considers
their findings, and the Response Generation Agent returns the final brief.

## Run locally

Prerequisites: Python 3.10 or later, Node.js, MongoDB, Ollama, and the configured model.
<<<<<<< HEAD
=======
PostgreSQL is optional and is used for workflow history and agent traces.
>>>>>>> Memory-&-Database-Developer
The default model is `qwen2.5:1.5b`; install it with `ollama pull qwen2.5:1.5b`
if it is not already available.

From `Project_Folder/`, start MongoDB and configure the backend environment:

```powershell
$env:MONGODB_URI="mongodb://127.0.0.1:27017"
$env:MONGODB_DATABASE="ai_decision_engine"
$env:ADMIN_USERNAME="Admin"
$env:ADMIN_PASSWORD="Admin@123"
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

<<<<<<< HEAD
=======
To enable PostgreSQL-backed workflow history, set `POSTGRES_ENABLED=true` and
configure the `POSTGRES_*` connection variables before starting the backend.
Without that flag, MongoDB-backed scenario, customer, and memory data remains
available and workflow run IDs are omitted.

>>>>>>> Memory-&-Database-Developer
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
`http://localhost:8000/docs`.

Configure `OLLAMA_BASE_URL` and `OLLAMA_MODEL` in the backend process environment
to use a different local Ollama endpoint or model.

<<<<<<< HEAD
Users receive recommendations immediately when the Decision Agent does not
request review. Low confidence, missing critical facts, or potentially
high-impact/irreversible decisions are saved for administrator review. The
admin can approve the AI draft or publish a manual recommendation; users see
the result only after it is published.
=======
Routine, low-impact, policy-compliant scenarios receive recommendations
without administrator approval. Review is reserved for unresolved critical
ambiguity or consequential cases, such as credible safety or medical danger,
suspected fraud or account compromise, legal or regulatory action,
discrimination, substantial or out-of-policy financial decisions, and
irreversible actions. The admin can approve the AI draft or publish a manual
recommendation; users see the result only after it is published.
>>>>>>> Memory-&-Database-Developer

## Analyst roles

1. Planning Agent
2. Research Agent
3. Analysis Agent
4. Decision Agent
5. Response Generation Agent

The API returns each agent's output and the Response Generation Agent's final
recommendation. The Research Agent identifies evidence and information to
verify; external research tools are not currently connected.
