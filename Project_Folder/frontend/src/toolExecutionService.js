import { apiRequest } from "./api";

// The backend does not provide this endpoint yet. See docs/tool_execution_api.md.
export const TOOL_EXECUTIONS_PATH = "/api/tool-executions";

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
    input: record.input,
    output: record.output,
    error: record.error,
  };
}

// Resolves to null when the backend has no tool execution endpoint.
export async function fetchToolExecutions(token) {
  let payload;
  try {
    payload = await apiRequest(TOOL_EXECUTIONS_PATH, token);
  } catch (error) {
    if (error.status === 404) return null;
    throw error;
  }
  if (!Array.isArray(payload)) {
    throw new Error("The tool execution service returned an unexpected response.");
  }
  return payload.map(normalize).sort((a, b) => (b.started || 0) - (a.started || 0));
}
