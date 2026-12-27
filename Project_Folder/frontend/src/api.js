export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export const UNAUTHORIZED_EVENT = "decision-engine:unauthorized";

// Reads are safe to give up on and retry. Writes are never cut off here: an
// analysis can legitimately take minutes.
export const READ_TIMEOUT_MS = 30000;

export async function apiRequest(path, token, options = {}) {
  const headers = { ...options.headers };
  if (token) headers.Authorization = `Bearer ${token}`;

  const isRead = !options.method || options.method === "GET";
  const controller = isRead && !options.signal ? new AbortController() : null;
  const timer = controller && setTimeout(() => controller.abort(), READ_TIMEOUT_MS);

  let response;
  let payload;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      ...(controller ? { signal: controller.signal } : {}),
    });
    if (response.status === 204) return null;
    try {
      payload = await response.json();
    } catch (parseError) {
      if (controller?.signal.aborted) throw parseError;
      payload = null;
    }
  } catch {
    if (controller?.signal.aborted) {
      throw new Error("The backend took too long to respond. Try again.");
    }
    throw new Error("Cannot connect to the backend. Check that it is running.");
  } finally {
    clearTimeout(timer);
  }

  if (response.ok && payload === null) {
    throw new Error("The backend returned an unreadable response.");
  }
  if (!response.ok) {
    let message = `Request failed with status ${response.status}.`;
    if (typeof payload?.detail === "string") {
      message = payload.detail;
    } else if (Array.isArray(payload?.detail)) {
      const details = payload.detail
        .map((item) => (typeof item?.msg === "string" ? item.msg : ""))
        .filter(Boolean)
        .join(" ");
      if (details) message = details;
    }
    const error = new Error(message);
    error.status = response.status;
    // A 401 without a token is a failed sign-in, not an expired session.
    if (response.status === 401 && token) {
      // A session can expire while the user is working. Notify the root app
      // so it clears stale token state instead of leaving a broken workspace.
      window.dispatchEvent(
        new CustomEvent(UNAUTHORIZED_EVENT, { detail: { status: 401 } }),
      );
    }
    throw error;
  }
  return payload;
}

// Reads the server-sent event stream with the normal bearer header, which
// EventSource cannot send. Resolves true when the server says it is finished.
async function readStream(path, token, onData, signal) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { Authorization: `Bearer ${token}`, Accept: "text/event-stream" },
    signal,
  });
  if (!response.ok) {
    if (response.status === 401) {
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT, { detail: { status: 401 } }));
    }
    const error = new Error(`Request failed with status ${response.status}.`);
    error.status = response.status;
    throw error;
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return false;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop();
    for (const block of blocks) {
      const lines = block.split("\n");
      const field = (name) => lines.find((line) => line.startsWith(`${name}: `))?.slice(name.length + 2);
      if (field("event") === "end") return true;
      if (field("event") === "progress") onData(JSON.parse(field("data")));
    }
  }
}

// Follows one execution (request id or run id), reconnecting until the server
// ends the stream or keepGoing() is false. Returns a function that stops it.
export function followProgress(ref, token, { onData, onError, keepGoing }) {
  const controller = new AbortController();
  const path = `/api/scenarios/progress/${encodeURIComponent(ref)}/stream`;
  (async () => {
    let failures = 0;
    while (!controller.signal.aborted) {
      try {
        const ended = await readStream(path, token, (data) => {
          failures = 0;
          onError("");
          onData(data);
        }, controller.signal);
        if (ended) return;
        failures = 0;
      } catch (error) {
        if (controller.signal.aborted) return;
        failures += 1;
        onError(error.status ? error.message : "Cannot connect to the backend.");
        if ([401, 403, 404].includes(error.status)) return;
      }
      if (!keepGoing()) return;
      await new Promise((resolve) => setTimeout(resolve, Math.min(10000, 500 * 2 ** failures)));
    }
  })();
  return () => controller.abort();
}
