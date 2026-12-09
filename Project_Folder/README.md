# AI Agent Coordination & Decision Engine

A multi-agent platform for coordinating enterprise workflows.

## Project structure

- `backend/` — agents, LLM provider, workflow orchestration, prompts and API.
- `tools/` — tools that agents use to retrieve information and execute actions.
- `database/` — database models and seed/migration scripts.
- `frontend/` — React + Vite dashboard (initialize the app here).
- `tests/` — unit, integration and end-to-end tests.
- `docs/` — architecture, API contracts and project documentation.

## Initial setup

1. Create and activate a Python virtual environment.
2. Install backend dependencies when `requirements.txt` is added.
3. Copy `.env.example` to `.env` and fill in your own credentials.
4. Initialize the React + Vite application inside `frontend/`.
5. Never commit `.env` or expose API keys.

## Team workflow

- Work on your assigned feature branch.
- Agree on shared JSON contracts before implementing integrations.
- Merge reviewed work into `dev`; protect `main` until release.
