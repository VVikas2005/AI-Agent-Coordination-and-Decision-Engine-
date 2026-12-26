# Cloud Deployment Guide

Deploy the frontend on **Cloudflare Pages**, the backend on **Render**, and enable
automatic deploys from the `Main` branch of
`kavyagudiwada/Development-of-Enterprise-Workflow-Platform-with-Decision-Automation-system`.

```
Browser (Cloudflare Pages)  ──VITE_API_BASE_URL──▶  FastAPI (Render)
                                                     ├── MongoDB Atlas (auth, runs, memory)
                                                     └── Ollama endpoint (LLM)
```

> The backend cannot run on Render with the local defaults
> (`mongodb://127.0.0.1:27017`, `http://127.0.0.1:11434`). You need a hosted
> MongoDB URI and a reachable Ollama URL before running scenarios in the cloud.

## 1. Set up MongoDB Atlas (free M0 cluster)

1. Create a cluster at <https://www.mongodb.com/atlas> (M0 Free is enough).
2. **Database Access** → Add a database user with a password (save it).
3. **Network Access** → Add IP `0.0.0.0/0` (Render's free tier uses dynamic egress IPs;
   on paid plans you can restrict to Render's static outbound IPs).
4. **Connect → Drivers → Python** → copy the `mongodb+srv://...` URI and insert
   the user/password. This value is your `MONGODB_URI`.

## 2. Arrange a reachable Ollama endpoint

The app calls `OLLAMA_BASE_URL` with the local `qwen2.5:1.5b` model. Choose one:

- **Your own GPU/CPU host** running Ollama (`OLLAMA_BASE_URL=https://your-host:11434`),
  protected by a firewall/reverse proxy; **or**
- **Cloudflare Tunnel** to your local Ollama (`cloudflared tunnel`), so Render can
  reach `http://127.0.0.1:11434` on your machine through a secure public hostname;
  **or**
- **Ollama Cloud**: note that `backend/llm/ollama_client.py` does not currently
  send a bearer `Authorization` header, so a plain URL or an authenticating reverse
  proxy is needed rather than a token-only endpoint.

Run `ollama pull qwen2.5:1.5b` on whichever host serves the model.

## 3. Deploy the backend on Render (auto-deploy on `Main`)

`render.yaml` is already in the repo root and configures:

- `branch: Main` and `autoDeployTrigger: commit` (deploys on every push to `Main`)
- `rootDir: Project_Folder`, `pip install -r backend/requirements.txt`
- `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
- `healthCheckPath: /health`
- `ADMIN_PASSWORD` generated automatically (view in Render → Environment)
- Cloudflare Pages `*.pages.dev` origins allowed by CORS

Steps:

1. Sign in at <https://dashboard.render.com> and connect your GitHub account
   (authorize the `kavyagudiwada/Development-of-Enterprise-Workflow-Platform-with-Decision-Automation-system` repo).
2. **New → Blueprint** → select that repository → branch `Main`.
3. Render detects `render.yaml`. Fill the prompted values:
   - `MONGODB_URI` = your `mongodb+srv://...` connection string
   - `OLLAMA_BASE_URL` = your reachable Ollama URL
   - `CORS_ORIGINS` = leave blank for now (add your custom domain later)
4. **Apply Blueprint**. Wait for the first deploy to finish.
5. Copy the service URL, e.g. `https://ai-agent-decision-engine-api.onrender.com`.
6. Verify **Settings → Build & Deploy → Auto Deploy** is **On** (commit trigger).
   The free plan sleeps after inactivity; upgrade the plan for always-on service.

## 4. Deploy the frontend on Cloudflare Pages (auto-deploy on `Main`)

1. Sign in at <https://dash.cloudflare.com> → **Workers & Pages → Create → Pages → Connect to Git**.
2. Authorize GitHub and select
   `kavyagudiwada/Development-of-Enterprise-Workflow-Platform-with-Decision-Automation-system`.
3. **Set up builds and deployments**:
   | Setting | Value |
   |---|---|
   | Production branch | `Main` |
   | Root directory | `Project_Folder/frontend` |
   | Framework preset | React (Vite) |
   | Build command | `npm run build` |
   | Build output directory | `dist` |
4. Add a build environment variable:
   - `VITE_API_BASE_URL` = your Render backend URL from step 3
     (e.g. `https://ai-agent-decision-engine-api.onrender.com`, no trailing slash)
   - Optional: `VITE_GOOGLE_CLIENT_ID` if using Google sign-in (also add your
     `pages.dev` origin to Google Cloud's Authorized JavaScript origins).
5. **Save and Deploy**. Your site will be live at `https://<project>.pages.dev`.
6. Git-connected Pages projects auto-deploy on every push to `Main`; confirm in
   **Settings → Builds & deployments**.

## 5. Wire up CORS and verify

1. If you attach a custom domain to the frontend (not `*.pages.dev`), set
   `CORS_ORIGINS=https://your-domain.com` in Render → Environment and redeploy.
2. Check the backend: `https://<render-service>.onrender.com/health` should return
   `{"status": "healthy", "mongodb": "connected", ...}`.
3. Open `https://<project>.pages.dev`, sign in (or sign up), and run a scenario.
   With the local `qwen2.5:1.5b` model a full 5-agent run takes several minutes;
   scenarios with critical missing information wait for Admin approval by design.

## 6. How automatic deployment works

Both platforms watch the `Main` branch:

```powershell
git add .
git commit -m "your change"
git push origin Main
```

Cloudflare Pages rebuilds the Vite frontend and Render rebuilds/restarts the
FastAPI backend automatically. Check each dashboard's **Deployments** tab to
confirm the newest commit SHA is live.
