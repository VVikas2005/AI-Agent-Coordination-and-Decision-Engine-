import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "./api";
import { RUN_STATUS } from "./runStatus";
import { recordedConfidence, statusMeta } from "./decisionData";
import LoadError from "./LoadError";
import ExecutionMonitor from "./ExecutionMonitor";

const seconds = (ms) => (ms == null ? "—" : `${(ms / 1000).toFixed(1)}s`);
const dayKey = (date) => `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;

export default function Dashboard({ token, isAnalyzing, requestId, onOpenRun, onExplain }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [runs, stats] = await Promise.all([
        apiRequest("/api/runs?limit=100", token),
        apiRequest("/api/runs/stats", token),
      ]);
      setData({ runs, total: stats.total_runs });
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setLoading(false);
    }
  }, [token]);

  // Reload on open and again when an analysis finishes.
  useEffect(() => {
    const timer = window.setTimeout(load, 0);
    return () => window.clearTimeout(timer);
  }, [load, isAnalyzing]);

  const runs = data?.runs || [];
  const count = (status) => runs.filter((run) => run.status === status).length;
  const completed = count("published");
  const rejected = count("rejected");
  const decided = completed + rejected;
  const times = runs.map((run) => run.duration_ms).filter((ms) => ms > 0);
  const average = times.length ? times.reduce((a, b) => a + b, 0) / times.length : null;
  const days = Array.from({ length: 14 }, (_, i) => {
    const date = new Date();
    date.setDate(date.getDate() - (13 - i));
    const total = runs.filter((run) => dayKey(new Date(run.created_at)) === dayKey(date)).length;
    return { date, total };
  });
  const peak = Math.max(1, ...days.map((day) => day.total));

  // Only published runs carry a recorded workflow summary.
  const traced = runs.map((run) => run.workflow_summary).filter((s) => s && Object.keys(s).length);
  const sum = (key) => traced.reduce((total, s) => total + (s[key] || 0), 0);
  const coordination = [
    ["Follow-up tasks run", sum("follow_ups")],
    ["Runs with parallel execution", sum("parallel_groups")],
    ["Retries", sum("retries")],
    ["Failed steps", sum("failures")],
    ["Published after human review", sum("human_review")],
  ];

  const cards = [
    ["Total runs", data?.total ?? "—", "All your saved analyses"],
    ["Success rate", decided ? `${Math.round((completed / decided) * 100)}%` : "—",
      decided ? `${completed} published, ${rejected} rejected` : "No decided runs yet"],
    ["Average execution time", seconds(average), `Across ${times.length} timed runs`],
    ["Awaiting action", data ? count("pending_review") + count("needs_clarification") + count("approved") : "—",
      "Not yet published or rejected"],
  ];

  return (
    <section className="dash">
      <header className="dash-head">
        <div>
          <h1>Dashboard</h1>
          <p>
            {data && data.total > runs.length
              ? `Breakdowns cover your latest ${runs.length} runs.`
              : "Your analysis activity and outcomes."}
          </p>
        </div>
        <button type="button" className="dash-btn" onClick={load} disabled={loading}>
          {loading ? "Refreshing…" : "Refresh"}
        </button>
      </header>
      {isAnalyzing && <p className="dash-note" role="status"><span className="agent-state agent-state--running">Running</span> An analysis is in progress.</p>}
      {error && (
        <LoadError
          message={data ? `${error} Showing the last loaded figures.` : error}
          onRetry={load}
          busy={loading}
        />
      )}
      {!data && loading && <p className="dash-card" role="status">Loading dashboard…</p>}
      {isAnalyzing && requestId && (
        <article className="dash-card">
          <ExecutionMonitor key={requestId} token={token} requestId={requestId} live />
        </article>
      )}

      <div className="dash-cards">
        {cards.map(([label, value, note]) => (
          <article className="dash-card" key={label}>
            <h2>{label}</h2>
            <strong>{value}</strong>
            <span>{note}</span>
          </article>
        ))}
      </div>

      {data && (
        <div className="dash-grid">
          <article className="dash-card dash-wide">
            <h2>Runs per day, last 14 days</h2>
            <ol className="dash-trend">
              {days.map(({ date, total }) => (
                <li key={dayKey(date)} title={`${date.toLocaleDateString()}: ${total} runs`}>
                  <b>{total || ""}</b>
                  <i style={{ height: `${(total / peak) * 100}px` }} />
                  <small>{date.getDate()}</small>
                </li>
              ))}
            </ol>
          </article>
          <article className="dash-card">
            <h2>Run outcomes</h2>
            {Object.entries(RUN_STATUS).map(([status, meta]) => (
              <div className="dash-row" key={status}>
                <span className={`agent-state agent-state--${meta.tone}`}>{meta.label}</span>
                <progress max={runs.length || 1} value={count(status)} aria-label={meta.label} />
                <b>{count(status)}</b>
              </div>
            ))}
          </article>
          {traced.length > 0 && (
            <article className="dash-card dash-full">
              <h2>Workflow coordination, {traced.length} published runs with a recorded trace</h2>
              {coordination.map(([label, value]) => (
                <p key={label}>{label}: <b>{value}</b></p>
              ))}
            </article>
          )}
          {runs[0] && (
            <article className="dash-card dash-full">
              <h2>Latest decision</h2>
              <p>{runs[0].scenario}</p>
              <p>
                Review: {statusMeta(runs[0].status).label}.
                {runs[0].status === "published" && recordedConfidence(runs[0]) && ` Confidence: ${recordedConfidence(runs[0])}.`}
              </p>
              <button type="button" className="dash-btn" onClick={() => onExplain(runs[0].run_id)}>
                Explain this decision
              </button>
            </article>
          )}
          <article className="dash-card dash-full">
            <h2>Recent runs</h2>
            {runs.length === 0 && <p>No analyses yet. Run a scenario in Workspace.</p>}
            {runs.slice(0, 5).map((run) => {
              const meta = statusMeta(run.status);
              return (
                <button type="button" className="dash-run" key={run.run_id} onClick={() => onOpenRun(run.run_id)}>
                  <span>{run.scenario}</span>
                  <span className={`agent-state agent-state--${meta.tone}`}>{meta.label}</span>
                  <small>{seconds(run.duration_ms || null)}</small>
                </button>
              );
            })}
          </article>
        </div>
      )}
    </section>
  );
}
