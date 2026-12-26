import { useCallback, useEffect, useState } from "react";
import { fetchToolExecutions, TOOL_EXECUTIONS_PATH, TOOL_STATUSES } from "./toolExecutionService";
import "./ToolExecutions.css";

const PAGE_SIZE = 50;
const NO_FILTERS = { agent: "", tool: "", status: "" };

const span = (ms) => {
  if (ms == null) return "—";
  if (ms < 1000) return `${Math.round(ms)}ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
  const seconds = Math.round(ms / 1000);
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
};

const hasValue = (value) => value !== undefined && value !== null && value !== "";
const format = (value) => (typeof value === "string" ? value : JSON.stringify(value, null, 2));
const unique = (rows, key) => [...new Set(rows.map((row) => row[key]))].sort();

function Filter({ label, value, options, onChange }) {
  return (
    <label>
      {label}
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">All</option>
        {options.map(([id, text]) => (
          <option key={id} value={id}>{text}</option>
        ))}
      </select>
    </label>
  );
}

function Execution({ row, now }) {
  const meta = TOOL_STATUSES[row.status] || { label: row.status || "Unknown", tone: "pending" };
  const duration =
    row.duration ?? (row.status === "running" && row.started ? Math.max(0, now - row.started) : null);
  const details = [["Input", row.input], ["Output", row.output], ["Error", row.error]]
    .filter(([, value]) => hasValue(value));

  return (
    <li>
      <details>
        <summary>
          <span className="tx-name">
            <strong>{row.tool}</strong>
            <small>Called by {row.agent}</small>
          </span>
          <span className={`agent-state agent-state--${meta.tone}`}>{meta.label}</span>
          <span className="tx-duration">{span(duration)}</span>
          <time dateTime={row.started ? new Date(row.started).toISOString() : undefined}>
            {row.started ? new Date(row.started).toLocaleString() : "Time not recorded"}
          </time>
        </summary>
        <div className="tx-body">
          {row.runId && <p>Run {row.runId}</p>}
          {details.map(([label, value]) => (
            <div key={label} className={label === "Error" ? "tx-error" : undefined}>
              <h3>{label}</h3>
              <pre tabIndex={0}>{format(value)}</pre>
            </div>
          ))}
          {!details.length && <p>No inputs, outputs or errors were recorded for this call.</p>}
        </div>
      </details>
    </li>
  );
}

export default function ToolExecutions({ token }) {
  // rows: undefined = not loaded yet, null = endpoint unavailable.
  const [data, setData] = useState({ rows: undefined, now: 0 });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [filters, setFilters] = useState(NO_FILTERS);
  const [limit, setLimit] = useState(PAGE_SIZE);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const rows = await fetchToolExecutions(token);
      setData({ rows, now: Date.now() });
      setError("");
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    const timer = window.setTimeout(load, 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const rows = data.rows || [];
  const running = rows.some((row) => row.status === "running");

  // Keep refreshing while something is running, including after a failed refresh.
  useEffect(() => {
    if (!running || loading) return undefined;
    const timer = window.setTimeout(load, 3000);
    return () => window.clearTimeout(timer);
  }, [running, loading, load]);

  const shown = rows.filter((row) =>
    Object.entries(filters).every(([key, value]) => !value || row[key] === value),
  );
  const change = (key) => (value) => {
    setFilters((current) => ({ ...current, [key]: value }));
    setLimit(PAGE_SIZE);
  };

  return (
    <section className="dash tx" aria-labelledby="tx-heading">
      <header className="dash-head">
        <div>
          <h1 id="tx-heading">Tool execution</h1>
          <p>Calls your agents made to tools, newest first.</p>
        </div>
        <button type="button" className="dash-btn" onClick={load} disabled={loading}>
          {loading ? "Refreshing…" : "Refresh"}
        </button>
      </header>

      {error && (
        <p className="dash-note dash-note--error" role="alert">
          Could not load tool executions: {error}
          {rows.length > 0 && " Showing the last loaded results."}
        </p>
      )}

      {data.rows === undefined && loading && (
        <div className="dash-card" role="status">Loading tool executions…</div>
      )}

      {data.rows === null && (
        <div className="dash-card" role="status">
          <h2>Tool execution data is not available</h2>
          <p>
            This backend does not record or serve tool calls yet, so there is no history to show.
            Records will appear here once it provides <code>GET {TOOL_EXECUTIONS_PATH}</code>.
          </p>
        </div>
      )}

      {data.rows && rows.length === 0 && (
        <div className="dash-card">
          <h2>No tool executions yet</h2>
          <p>Tool calls will appear here after an agent uses a tool.</p>
        </div>
      )}

      {rows.length > 0 && (
        <>
          <div className="dash-cards">
            {Object.entries(TOOL_STATUSES).map(([status, meta]) => (
              <article className="dash-card" key={status}>
                <h2>{meta.label}</h2>
                <strong>{rows.filter((row) => row.status === status).length}</strong>
              </article>
            ))}
          </div>
          <div className="dash-card">
            <h2>Execution history</h2>
            <div className="tx-filters">
              <Filter label="Agent" value={filters.agent} onChange={change("agent")}
                options={unique(rows, "agent").map((name) => [name, name])} />
              <Filter label="Tool" value={filters.tool} onChange={change("tool")}
                options={unique(rows, "tool").map((name) => [name, name])} />
              <Filter label="Status" value={filters.status} onChange={change("status")}
                options={Object.entries(TOOL_STATUSES).map(([id, meta]) => [id, meta.label])} />
              <button type="button" className="dash-btn" onClick={() => setFilters(NO_FILTERS)}
                disabled={!Object.values(filters).some(Boolean)}>
                Clear filters
              </button>
            </div>
            <p aria-live="polite">{shown.length} of {rows.length} executions</p>
            {shown.length === 0 && <p>No executions match these filters.</p>}
            <ul className="tx-list">
              {shown.slice(0, limit).map((row) => (
                <Execution key={row.id} row={row} now={data.now} />
              ))}
            </ul>
            {shown.length > limit && (
              <button type="button" className="dash-btn" onClick={() => setLimit(limit + PAGE_SIZE)}>
                Show more
              </button>
            )}
          </div>
        </>
      )}
    </section>
  );
}
