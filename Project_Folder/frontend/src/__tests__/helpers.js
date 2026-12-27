// Test-only stand-ins for the backend. Nothing here ships with the application.
import { vi } from "vitest";

export const reply = (body, status = 200) => ({
  ok: status < 400,
  status,
  json: async () => body,
});

// routes: [[method, pathPattern, handler]] - the first match answers.
export function stubBackend(routes) {
  const calls = [];
  vi.stubGlobal("fetch", vi.fn(async (url, options = {}) => {
    const { pathname, search } = new URL(url);
    const method = options.method || "GET";
    const body = options.body ? JSON.parse(options.body) : undefined;
    calls.push({ method, path: pathname + search, body });
    const match = routes.find(([m, pattern]) => m === method && pattern.test(pathname + search));
    if (!match) return reply({ detail: "Not found." }, 404);
    return match[2]({ path: pathname + search, body });
  }));
  return calls;
}

export const review = (over = {}) => ({
  id: "r1",
  username: "asha",
  scenario: "Should we change supplier?",
  model: "test-model",
  status: "pending_review",
  run_id: "RUN-1",
  draft_recommendation: "Keep the current supplier.",
  final_recommendation: null,
  agents: [],
  approval_reason: "Low confidence.",
  review_action: null,
  audit_log: [],
  comments: [],
  version: 1,
  created_at: "2026-01-01T10:00:00Z",
  evidence: {},
  report: {},
  decision_outcome: "final",
  confidence: "low",
  ...over,
});
