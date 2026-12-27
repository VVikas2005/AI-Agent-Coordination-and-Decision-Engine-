import { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchToolExecution, fetchToolExecutions, PAGE_SIZE, TOOL_EXECUTIONS_PATH, TOOL_STATUSES,
} from "./toolExecutionService";
import "./ToolExecutions.css";

const NO_FILTERS = { agent: "", tool: "", status: "", username: "" };

const span = (ms) => {
  if (ms == null) return "—";
  if (ms < 1) return "<1ms";
  if (ms < 1000) return `${Math.round(ms)}ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
  const seconds = Math.round(ms / 1000);
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
};

const hasValue = (value) => value !== undefined && value !== null && value !== "";
const format = (value) => (typeof value === "string" ? value : JSON.stringify(value, null, 2));
const TOOL_LABELS = {
  language_model: "Language model request",
  search_past_runs: "Past run search",
  score_options: "Option scoring",
  validate_output: "Output validation",
};
const label = (tool) => TOOL_LABELS[tool] || tool;

function Performance({ stats }) {
  return (
    <div className="dash-card">
      <h2>Performance by tool</h2>
      <div className="tx-scroll">
        <table>
          <thead>
            <tr><th>Tool</th><th>Calls</th><th>Success</th><th>Average</th><th>Slowest</th><th>Retried</th><th>Failed</th></tr>
          </thead>
          <tbody>
            {stats.map((tool) => {
              const done = tool.calls - tool.running;
              return (
                <tr key={tool.tool_name}>
                  <th scope="row">{label(tool.tool_name)}</th>
                  <td>{tool.calls}</td>
                  <td>{done ? `${Math.round((100 * tool.completed) / done)}%` : "—"}</td>
                  <td>{span(tool.average_ms)}</td>
                  <td>{span(tool.slowest_ms)}</td>
                  <td>{tool.retried}</td>
                  <td>{tool.failed}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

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

function Details({ row, token, admin }) {
  const [state, setState] = useState({ record: null, error: "" });
  const [attempt, setAttempt] = useState(0);

  // Loaded when the row is opened, and again if its status changes while open.
  useEffect(() => {
    let current = true;
    fetchToolExecution(token, row.id, admin)
      .then((record) => current && setState({ record, error: "" }))
      .catch((error) => current && setState({ record: null, error: error.message }));
    return () => { current = false; };
  }, [token, admin, row.id, row.status, attempt]);

  const { record, error } = state;
  if (error) {
    return (
      <p className="dash-note dash-note--error" role="alert">
        Could not load details: {error}{" "}
        <button type="button" className="dash-btn" onClick={() => setAttempt(attempt + 1)}>Retry</button>
      </p>
    );
  }
  if (!record) return <p role="status">Loading details…</p>;
  const details = [["Input", record.input], ["Output", record.output], ["Error", record.error]]
    .filter(([, value]) => hasValue(value));
  return (
    <>
      {record.withheld && (
        <p>
          {admin
            ? "Inputs and outputs are not shown: this call is not linked to a reviewable run."
            : "Inputs and outputs are shown once the run is published."}
        </p>
      )}
      {details.map(([title, value]) => (
        <div key={title} className={title === "Error" ? "tx-error" : undefined}>
          <h3>{title}</h3>
          <pre tabIndex={0}>{format(value)}</pre>
        </div>
      ))}
      {!details.length && !record.withheld && <p>No inputs, outputs or errors were recorded for this call.</p>}
    </>
  );
}

function Execution({ row, now, token, admin }) {
  const [open, setOpen] = useState(false);
  const meta = TOOL_STATUSES[row.status] || { label: row.status || "Unknown", tone: "pending" };
  const duration =
    row.duration ?? (row.status === "running" && row.started ? Math.max(0, now - row.started) : null);

  return (
    <li>
      <details onToggle={(event) => setOpen(event.currentTarget.open)}>
        <summary>
          <span className="tx-name">
            <strong>{label(row.tool)}</strong>
            <small>{admin && `${row.username || "Unknown user"} · `}Called by {row.agent}{row.attempt > 1 && `, attempt ${row.attempt}`}</small>
          </span>
          <span className={`agent-state agent-state--${meta.tone}`}>{meta.label}</span>
          <span className="tx-duration">{span(duration)}</span>
          <time dateTime={row.started ? new Date(row.started).toISOString() : undefined}>
            {row.started ? new Date(row.started).toLocaleString() : "Time not recorded"}
          </time>
        </summary>
        <div className="tx-body">
          {row.runId && <p>Run {row.runId}</p>}
          {row.category && <p>{row.category === "model" ? "Model request" : "Internal workflow step"}</p>}
          {open && <Details row={row} token={token} admin={admin} />}
        </div>
      </details>
    </li>
  );
}

export default function ToolExecutions({ token, admin = false }) {
  // result: undefined = not loaded yet, null = endpoint unavailable.
  const [data, setData] = useState({ result: undefined, now: 0 });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [filters, setFilters] = useState(NO_FILTERS);
  const [page, setPage] = useState(1);
  const latestRequest = useRef(0);

  const load = useCallback(async () => {
    const request = ++latestRequest.current;
    setLoading(true);
    try {
      const result = await fetchToolExecutions(token, { page, filters, admin });
      if (request !== latestRequest.current) return; // a newer filter or page won
      setData({ result, now: Date.now() });
      setError("");
    } catch (loadError) {
      if (request === latestRequest.current) setError(loadError.message);
    } finally {
      if (request === latestRequest.current) setLoading(false);
    }
  }, [token, page, filters, admin]);

  useEffect(() => {
    const timer = window.setTimeout(load, 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const { result } = data;
  const rows = result?.items || [];
  const everything = result ? Object.values(result.counts).reduce((a, b) => a + b, 0) : 0;
  // Also refresh briefly after the newest call, to bridge the gap between two calls.
  const running = Boolean(result) && (result.counts.running > 0 || data.now - (result.latest || 0) < 15000);

  // Keep refreshing while something is running, including after a failed refresh.
  useEffect(() => {
    if (!running || loading) return undefined;
    const timer = window.setTimeout(load, 3000);
    return () => window.clearTimeout(timer);
  }, [running, loading, load]);

  const change = (key) => (value) => {
    setFilters((current) => ({ ...current, [key]: value }));
    setPage(1);
  };
  const pages = result ? Math.max(1, Math.ceil(result.total / PAGE_SIZE)) : 1;
  const names = (list) => (list || []).map((name) => [name, name]);

  return (
    <section className="dash tx" aria-labelledby="tx-heading">
      <header className="dash-head">
        <div>
          <h1 id="tx-heading">{admin ? "Tool monitoring" : "Tool execution"}</h1>
          <p>Model requests and workflow steps run for {admin ? "all users" : "you"}, newest first.</p>
        </div>
        <button type="button" className="dash-btn" onClick={load} disabled={loading}>
          {loading ? "Refreshing…" : "Refresh"}
        </button>
      </header>

      {error && (
        <p className="dash-note dash-note--error" role="alert">
          Could not load tool executions: {error}
          {result && " Showing the last loaded results."}
        </p>
      )}

      {result === undefined && loading && (
        <div className="dash-card" role="status">Loading tool executions…</div>
      )}

      {result === null && (
        <div className="dash-card" role="status">
          <h2>Tool execution data is not available</h2>
          <p>
            The running backend does not serve tool history. Restart it with the latest code.
            Records will appear here once it provides <code>GET {TOOL_EXECUTIONS_PATH}</code>.
          </p>
        </div>
      )}

      {result && everything === 0 && (
        <div className="dash-card">
          <h2>No tool executions yet</h2>
          <p>Calls will appear here after you run an analysis in Workspace.</p>
        </div>
      )}

      {everything > 0 && (
        <>
          <div className="dash-cards">
            {Object.entries(TOOL_STATUSES).map(([status, meta]) => (
              <article className="dash-card" key={status}>
                <h2>{meta.label}</h2>
                <strong>{result.counts[status]}</strong>
              </article>
            ))}
          </div>
          <Performance stats={result.performance} />
          <div className="dash-card">
            <h2>Execution history</h2>
            <div className="tx-filters">
              <Filter label="Agent" value={filters.agent} onChange={change("agent")}
                options={names(result.agents)} />
              <Filter label="Tool" value={filters.tool} onChange={change("tool")}
                options={result.tools.map((name) => [name, label(name)])} />
              <Filter label="Status" value={filters.status} onChange={change("status")}
                options={Object.entries(TOOL_STATUSES).map(([id, meta]) => [id, meta.label])} />
              {admin && (
                <Filter label="User" value={filters.username} onChange={change("username")}
                  options={names(result.users)} />
              )}
              <button type="button" className="dash-btn" onClick={() => { setFilters(NO_FILTERS); setPage(1); }}
                disabled={!Object.values(filters).some(Boolean)}>
                Clear filters
              </button>
            </div>
            <p aria-live="polite">{result.total} of {everything} executions{loading && " · updating…"}</p>
            {result.total === 0 && <p>No executions match these filters.</p>}
            <ul className="tx-list">
              {rows.map((row) => (
                <Execution key={row.id} row={row} now={data.now} token={token} admin={admin} />
              ))}
            </ul>
            {pages > 1 && (
              <nav className="tx-pager" aria-label="Execution history pages">
                <button type="button" className="dash-btn" disabled={result.page <= 1 || loading}
                  onClick={() => setPage(result.page - 1)}>Previous</button>
                <span>Page {result.page} of {pages}</span>
                <button type="button" className="dash-btn" disabled={result.page >= pages || loading}
                  onClick={() => setPage(result.page + 1)}>Next</button>
              </nav>
            )}
          </div>
        </>
      )}
    </section>
  );
}
