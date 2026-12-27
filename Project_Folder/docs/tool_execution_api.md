# Tool execution API

Status: **implemented in Stages 7 and 7.1. Needs backend team review.**

## What is recorded

| `tool_name` | `category` | Source |
|---|---|---|
| `language_model` | `model` | every HTTP request to Ollama made during an analysis, including retries |
| `search_past_runs` | `workflow` | long-term memory lookup |
| `score_options` | `workflow` | decision matrix scoring |
| `validate_output` | `workflow` | per-agent output validation |

The eight business tools in `app/tools/registry.py` are **not** recorded or connected (see below).

## Endpoints

| Route | Access |
|---|---|
| `GET /api/tool-executions` | signed-in user, own records |
| `GET /api/tool-executions/{id}` | owner only (404 otherwise) |
| `GET /api/admin/tool-executions` | administrators, all users |
| `GET /api/admin/tool-executions/{id}` | administrators |

List parameters: `page`, `page_size` (1 to 100, default 25), `agent`, `tool`, `status`, and `username`
(admin only). The response holds `items, total, page, page_size, counts, performance, agents, tools,
users, latest_started_at`. Items carry no input, output or error. **This replaces the Stage 7 array response.**
The detail route adds `input, output, error, withheld`.

- Owner: analysis content is withheld until the run is approved and not manually replaced.
  "Enhance with AI" content is visible to its author.
- Admin: content is shown only for calls linked to a run. Failed analyses and Enhance calls show metadata and errors.

## Personal data

Email addresses, phone numbers, card and account numbers, 12-digit IDs, PAN, SSN, IPv4 addresses, tokens,
API keys and labelled passwords are masked before storage (and again when read, for older records).
Matching is pattern based: **names, postal addresses and unlabelled secrets are not detected**, and some
long ordinary numbers are masked too. The model still receives the original text, and other
collections and logs are unchanged.

## Retention

`TOOL_HISTORY_RETENTION_DAYS` (default 30; 0 keeps records forever) drives a MongoDB TTL index,
rebuilt at startup if the value changes. It applies to existing records, so **older ones are deleted
after the first start**. Expired records are hidden at once; MongoDB removes them within about a minute.

## For the backend team to review

- New admin routes in `backend/api/routes/admin.py`; they use the existing `require_admin`.
- The database user needs permission to create and drop indexes on `tool_executions`.
- "Enhance with AI" requests are now recorded.

## Connecting the business tools later

1. Commit the missing modules: `app/common/exceptions.py`,
   `app/tools/{tool_wrapper,order_api,notification,finance_escalation}.py`, `db/models.py`,
   `db/postgre.py`, `database/models.py`, `db/repository/{orders,payments,customers,workflows,history}.py`.
2. Decide how agents choose and call tools, and which write actions need approval.
3. Record each call inside `registry.call_tool()` with
   `tool_executions.call(name, "business", kwargs)`; set `record["output"]`, and set
   `record["error"]` when the `ToolResponse` is unsuccessful.
