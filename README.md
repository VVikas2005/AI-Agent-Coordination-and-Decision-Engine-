# AI Agent Coordination & Decision Engine

## Live deployment

| Service | Link |
| --- | --- |
| Frontend (Cloudflare Pages) | https://development-of-enterprise-workflow-platform-with-decision.pages.dev/ |
| Backend API (Render) | https://ai-agent-decision-engine-api.onrender.com |
| Health check | https://ai-agent-decision-engine-api.onrender.com/health |
| Agents endpoint | https://ai-agent-decision-engine-api.onrender.com/api/agents |

Pushes to `Main` in
[`VVikas2005/AI-Agent-Coordination-and-Decision-Engine-`](https://github.com/VVikas2005/AI-Agent-Coordination-and-Decision-Engine-/tree/Main)
automatically deploy to these links. See [`DEPLOYMENT.md`](DEPLOYMENT.md) for setup details.

The canonical application lives in [`Project_Folder/`](Project_Folder/). It contains the single `backend/` and `frontend/` tree used by the project, along with the local `.venv/`, database helpers, tests, and documentation.

Start the backend and frontend from `Project_Folder/` as described in [`Project_Folder/README.md`](Project_Folder/README.md). The root-level duplicate folders from earlier merges have been consolidated into this project root; any unique modules and tests were preserved under `Project_Folder/app/` and `Project_Folder/tests/`.