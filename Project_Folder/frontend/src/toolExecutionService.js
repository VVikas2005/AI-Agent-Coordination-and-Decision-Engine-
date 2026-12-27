import { apiRequest } from "./api";

// See docs/tool_execution_api.md.
export const TOOL_EXECUTIONS_PATH = "/api/tool-executions";
export const PAGE_SIZE = 25;
const base = (admin) => (admin ? "/api/admin/tool-executions" : TOOL_EXECUTIONS_PATH);

export const TOOL_STATUSES = {
  running: { label: "Running", tone: "running" },
  completed: { label: "Completed", tone: "completed" },
  failed: { label: "Failed", tone: "failed" },
  retried: { label: "Retried", tone: "retried" },
};

const time = (value) => (value ? Date.parse(value) || null : null);

function normalize(record) {
  const started = time(record.started_at);
  const finished = time(record.finished_at);
  return {
    id: record.id,
    tool: record.tool_name || "Unknown tool",
    agent: record.agent || "Unknown agent",
    status: String(record.status || "").toLowerCase(),
    started,
    duration:
      record.duration_ms ?? (started && finished ? Math.max(0, finished - started) : null),
    runId: record.run_id,
    username: record.username,
    category: record.category,
    attempt: record.attempt,
    withheld: Boolean(record.withheld),
    input: record.input,
    output: record.output,
    error: record.error,
  };
}

// One page of summaries. Resolves to null when the backend has no such endpoint.
export async function fetchToolExecutions(token, { page, filters, admin }) {
  const params = new URLSearchParams({ page, page_size: PAGE_SIZE });
  Object.entries(filters).forEach(([key, value]) => value && params.set(key, value));
  let payload;
  try {
    payload = await apiRequest(`${base(admin)}?${params}`, token);
  } catch (error) {
    if (error.status === 404) return null;
    throw error;
  }
  if (!Array.isArray(payload?.items)) {
    throw new Error("The tool execution service returned an unexpected response.");
  }
  return { ...payload, items: payload.items.map(normalize), latest: time(payload.latest_started_at) };
}

// Inputs, outputs and errors of one execution.
export async function fetchToolExecution(token, id, admin) {
  return normalize(await apiRequest(`${base(admin)}/${encodeURIComponent(id)}`, token));
}
