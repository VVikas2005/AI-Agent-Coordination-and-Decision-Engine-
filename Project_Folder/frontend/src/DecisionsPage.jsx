import { useEffect, useState } from "react";
import { apiRequest } from "./api";
import { REVIEW_STATUS, statusMeta } from "./decisionData";
import DecisionView from "./DecisionView";
import LoadError from "./LoadError";

export default function DecisionsPage({ token, initialRunId }) {
  const [runs, setRuns] = useState(null);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState(initialRunId || null);
  const [detail, setDetail] = useState({ run: null, error: "" });
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let current = true;
    apiRequest("/api/runs?limit=100", token)
      .then((data) => {
        if (!current) return;
        setRuns(data);
        setError("");
        setSelected((id) => id || data[0]?.run_id || null);
      })
      .catch((e) => current && setError(e.message));
    return () => { current = false; };
  }, [token, version]);

  useEffect(() => {
    if (!selected) return undefined;
    let current = true;
    apiRequest(`/api/runs/${encodeURIComponent(selected)}`, token)
      .then((run) => current && setDetail({ run, error: "", id: selected }))
      .catch((e) => current && setDetail({ run: null, error: e.message, id: selected }));
    return () => { current = false; };
  }, [token, selected, version]);

  const shown = (runs || []).filter((run) => !filter || run.status === filter);
  const loading = selected && detail.id !== selected;

  return (
    <section className="dash di-page" aria-labelledby="di-heading">
      <header className="dash-head">
        <div>
          <h1 id="di-heading">Decisions</h1>
          <p>See what was decided, why, and where it stands in review.</p>
        </div>
        <button type="button" className="dash-btn" onClick={() => setVersion((v) => v + 1)}>Refresh</button>
      </header>
      {error && <LoadError message={`Could not load decisions: ${error}`} onRetry={() => setVersion((v) => v + 1)} />}
      {!runs && !error && <p className="dash-card" role="status">Loading decisions…</p>}
      {runs?.length === 0 && <p className="dash-card">No decisions yet. Run a scenario in Workspace.</p>}
      {runs?.length > 0 && (
        <div className="di-layout">
          <div className="dash-card">
            <label className="di-filter">
              Review status
              <select value={filter} onChange={(e) => setFilter(e.target.value)}>
                <option value="">All ({runs.length})</option>
                {Object.entries(REVIEW_STATUS).map(([id, meta]) => (
                  <option key={id} value={id}>
                    {meta.label} ({runs.filter((r) => r.status === id).length})
                  </option>
                ))}
              </select>
            </label>
            {!shown.length && <p>No decisions have this status.</p>}
            <div className="di-list">
              {shown.map((run) => (
                <button type="button" key={run.run_id} aria-pressed={run.run_id === selected}
                  onClick={() => setSelected(run.run_id)}>
                  <span>{run.scenario}</span>
                  <small>
                    {statusMeta(run.status).label}, {new Date(run.created_at).toLocaleDateString()}
                  </small>
                </button>
              ))}
            </div>
          </div>
          <div>
            {loading && <p className="dash-card" role="status">Loading decision…</p>}
            {!loading && detail.error && (
              <LoadError message={`Could not load this decision: ${detail.error}`} onRetry={() => setVersion((v) => v + 1)} />
            )}
            {!loading && detail.run && <DecisionView run={detail.run} runs={runs} token={token} onChanged={() => setVersion((v) => v + 1)} />}
          </div>
        </div>
      )}
    </section>
  );
}
