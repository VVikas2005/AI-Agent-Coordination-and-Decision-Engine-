export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export const UNAUTHORIZED_EVENT = "decision-engine:unauthorized";

export async function apiRequest(path, token, options = {}) {
  const headers = { ...options.headers };
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new Error("Cannot connect to the backend. Check that it is running.");
  }

  if (response.status === 204) return null;

  let payload;
  try {
    payload = await response.json();
  } catch {
    payload = null;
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
    if (response.status === 401) {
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


