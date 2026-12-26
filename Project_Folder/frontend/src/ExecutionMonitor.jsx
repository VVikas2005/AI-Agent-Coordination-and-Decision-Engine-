import { useEffect, useState } from "react";
import { apiRequest } from "./api";
import { AGENT_STEPS, normalizeAgentStatus } from "./WorkspaceVisuals";
import WorkflowGraph from "./WorkflowGraph";
import "./ExecutionMonitor.css";

const NAMES = { response: "Response Generation" };
const clock = (ms) => new Date(ms).toLocaleTimeString();
const span = (ms) => (ms < 60000 ? `${(ms / 1000).toFixed(1)}s` : `${Math.floor(ms / 60000)}m ${Math.round((ms % 60000) / 1000)}s`);

export default function ExecutionMonitor({ token, requestId, live, result }) {
  const [progress, setProgress] = useState(null);
  const [pollError, setPollError] = useState("");

  // Poll while running; the effect re-runs once when `live` ends for a final read.
  useEffect(() => {
    if (!requestId) return undefined;
    let stopped = false;
    let timer;
    const poll = async () => {
      try {
        const data = await apiRequest(`/api/scenarios/progress/${encodeURIComponent(requestId)}`, token);
        if (stopped) return;
        setProgress(data);
        setPollError("");
      } catch (error) {
        if (!stopped) setPollError(error.message);
      }
      if (!stopped && live) timer = setTimeout(poll, 1500);
    };
    poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [requestId, live, token]);

  const rows = AGENT_STEPS.map((step) => {
    const tracked = progress?.agents.find((a) => a.id === step.id);
    const output = result?.agents?.find((a) => a.id === step.id);
    const saved = result?.agent_statuses?.find((a) => a.id === step.id);
    const status = tracked?.status || saved?.status || output?.status || "pending";
    const start = tracked ? Date.parse(tracked.started_at) : null;
    const end = tracked?.finished_at ? Date.parse(tracked.finished_at) : null;
    const until = end ?? (start && live ? Date.parse(progress.server_time) : null);
    return {
      id: step.id,
      name: NAMES[step.id] || step.short,
      status,
      ...normalizeAgentStatus(status),
      start,
      end,
      duration: start && until ? Math.max(0, until - start) : null,
      error: tracked?.error || output?.error || saved?.message,
      retries: tracked?.retries || [],
      output: output?.status === "completed" ? output.analysis : "",
    };
  });

  const timed = rows.filter((r) => r.duration !== null);
  const origin = Math.min(...timed.map((r) => r.start));
  const total = Math.max(1, ...timed.map((r) => r.start - origin + r.duration));
  const done = rows.filter((r) => r.status === "completed").length;

  if (!live && !timed.length && !result?.agents?.length && !result?.agent_statuses?.length) return null;

  return (
    <section className="xm" aria-label="Agent execution monitor">
      <header className="xm-head">
        <h3>Agent execution</h3>
        <span aria-live="polite">{done} of {rows.length} completed</span>
      </header>
      {pollError && <p className="xm-error" role="alert">Live updates interrupted: {pollError}</p>}
      <WorkflowGraph rows={rows} result={result} live={live} clock={clock} span={span} />
      <ol className="xm-list">
        {rows.map((r) => (
          <li key={r.id} className={`xm-row xm-row--${r.tone}`} aria-current={r.status === "running" ? "step" : undefined}>
            <div className="xm-line">
              <strong>{r.name}</strong>
              <span className="xm-status">{r.label}</span>
              <span className="xm-time">{r.duration !== null ? span(r.duration) : ""}</span>
            </div>
            <div className="xm-track" aria-hidden="true">
              {r.duration !== null && (
                <span style={{ left: `${((r.start - origin) / total) * 100}%`, width: `${(r.duration / total) * 100}%` }} />
              )}
            </div>
            <small>
              {r.start
                ? `Started ${clock(r.start)}${r.end ? `, finished ${clock(r.end)}` : ""}`
                : r.status === "pending" ? "Not started" : "Timing not recorded for this run"}
            </small>
            {r.retries.map((item) => (
              <small key={item.at} className="xm-retry">Retry at {clock(Date.parse(item.at))}: {item.reason}</small>
            ))}
            {r.error && <p className="xm-error">{r.error}</p>}
            {r.output && (
              <details>
                <summary>View output</summary>
                <pre>{r.output}</pre>
              </details>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
