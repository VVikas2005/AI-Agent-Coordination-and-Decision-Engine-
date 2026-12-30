import {
  User,
  Compass,
  Search,
  BarChart2,
  Scale,
  Send,
  FileCheck2,
  CheckCircle2,
  Loader2,
  AlertCircle,
  Clock,
  ArrowRight,
  Sparkles,
} from "lucide-react";

const FLOW = [
  { id: "input", step: "01", label: "User Task", role: "Scenario intake", Icon: User },
  { id: "planning", step: "02", label: "Planning Agent", role: "Scope & constraints", Icon: Compass },
  { id: "research", step: "03", label: "Research Agent", role: "Evidence & unknowns", Icon: Search },
  { id: "analysis", step: "04", label: "Analysis Agent", role: "Options & trade-offs", Icon: BarChart2 },
  { id: "decision", step: "05", label: "Decision Agent", role: "Recommendation & risk", Icon: Scale },
  { id: "response", step: "06", label: "Response Agent", role: "Executive brief", Icon: Send },
  { id: "output", step: "07", label: "Final Output", role: "Decision ready", Icon: FileCheck2 },
];

function normalize(status) {
  const s = String(status || "").toLowerCase();
  if (["completed", "complete", "done", "success", "approved", "final"].includes(s)) return "completed";
  if (["running", "in_progress", "active"].includes(s)) return "running";
  if (["failed", "error", "rejected"].includes(s)) return "failed";
  if (["pending", "queued", "waiting"].includes(s)) return "pending";
  return "unknown";
}

function tone(status) {
  const n = normalize(status);
  if (n === "completed") return "success";
  if (n === "running") return "warning";
  if (n === "failed") return "danger";
  return "neutral";
}

function labelFor(status) {
  const n = normalize(status);
  if (n === "completed") return "Completed";
  if (n === "running") return "In progress";
  if (n === "failed") return "Failed";
  if (n === "pending") return "Pending";
  return "Not reported";
}

function StatusIcon({ status }) {
  const n = normalize(status);
  if (n === "completed") return <CheckCircle2 size={14} />;
  if (n === "running") return <Loader2 size={14} className="sa-spin" />;
  if (n === "failed") return <AlertCircle size={14} />;
  return <Clock size={14} />;
}

export default function WorkflowTrackingPage({ result, isAnalyzing, onNavigate }) {
  const agentStatuses = result?.agent_statuses || {};
  const agents = Array.isArray(result?.agents) ? result.agents : [];
  const runStatus = result?.status || (isAnalyzing ? "running" : "idle");
  const hasRun = Boolean(result);

  const stages = FLOW.map((stage) => {
    if (stage.id === "input") {
      const s = hasRun ? "completed" : "pending";
      return {
        ...stage,
        status: s,
        detail: hasRun ? "Scenario submitted to the coordination engine." : "Waiting for task submission.",
      };
    }
    if (stage.id === "output") {
      const s = hasRun
        ? normalize(runStatus) === "failed"
          ? "failed"
          : normalize(runStatus) === "completed" || (!isAnalyzing && result?.recommendation)
            ? "completed"
            : "running"
        : "pending";
      const detail = hasRun
        ? result?.recommendation
          ? "Final executive brief is ready."
          : "Output will appear when the run completes."
        : "Waiting for a completed run.";
      return { ...stage, status: s, detail };
    }
    const raw = agentStatuses[stage.id] || agents.find((a) => a.id === stage.id)?.status;
    const n = raw ? normalize(raw) : hasRun ? (isAnalyzing ? "pending" : "unknown") : "pending";
    const agent = agents.find((a) => a.id === stage.id);
    const detail =
      agent?.summary ||
      agent?.error ||
      (raw
        ? `Status: ${raw}`
        : hasRun
          ? "No per-stage status reported for this run."
          : "Waiting for task submission.");
    return {
      ...stage,
      status: n,
      detail,
      timestamp: agent?.completed_at || agent?.timestamp || null,
      error: agent?.error || null,
    };
  });

  const completedCount = stages.filter((s) => s.status === "completed").length;
  const progressPct = Math.round((completedCount / stages.length) * 100);

  return (
    <div className="sa-page">
      <section className="sa-panel">
        <div className="sa-panel-head">
          <div>
            <p className="sa-panel-eyebrow">ORCHESTRATION PIPELINE</p>
            <h3 className="sa-panel-title">Workflow execution tracking</h3>
            <p className="sa-panel-sub">
              Real-time stage progression across the 5-agent decision pipeline
            </p>
          </div>
          <div className="sa-panel-head-actions">
            <span className={`sa-pill sa-pill--${tone(runStatus)}`}>
              <StatusIcon status={runStatus} />
              <span>{hasRun ? `Run: ${String(runStatus).replaceAll("_", " ")}` : "No active run"}</span>
            </span>
          </div>
        </div>

        <div className="sa-wf-progress-wrap">
          <div className="sa-wf-progress-meta">
            <span>Pipeline completion</span>
            <strong>{completedCount} of {stages.length} stages ({progressPct}%)</strong>
          </div>
          <div className="sa-wf-progress-track" role="progressbar" aria-valuenow={progressPct} aria-valuemin={0} aria-valuemax={100}>
            <div className="sa-wf-progress-fill" style={{ width: `${progressPct}%` }} />
          </div>
        </div>

        {!hasRun && (
          <div className="sa-empty-inline">
            <p>No workflow run selected. Submit a scenario in AI Workspace to track live execution.</p>
            <button type="button" className="sa-btn sa-btn-primary" onClick={() => onNavigate("workspace")}>
              <Sparkles size={15} />
              <span>Go to AI Workspace</span>
            </button>
          </div>
        )}

        <div className="sa-wf-pipeline" aria-label="Workflow stages">
          {stages.map((stage, index) => {
            const StageIcon = stage.Icon;
            const stageTone = tone(stage.status);
            return (
              <div key={stage.id} className="sa-wf-step-wrap">
                <article className={`sa-wf-card sa-wf-card--${stageTone}`}>
                  <div className="sa-wf-card-head">
                    <span className="sa-wf-step-num">{stage.step}</span>
                    <span className={`sa-pill sa-pill--${stageTone}`}>
                      <StatusIcon status={stage.status} />
                      <span>{labelFor(stage.status)}</span>
                    </span>
                  </div>
                  <div className="sa-wf-card-identity">
                    <span className={`sa-wf-icon sa-wf-icon--${stageTone}`}>
                      <StageIcon size={17} />
                    </span>
                    <div>
                      <h4 className="sa-wf-title">{stage.label}</h4>
                      <span className="sa-wf-role">{stage.role}</span>
                    </div>
                  </div>
                  <p className="sa-wf-detail">{stage.detail}</p>
                  {stage.timestamp ? (
                    <p className="sa-wf-meta">{new Date(stage.timestamp).toLocaleString()}</p>
                  ) : null}
                  {stage.error ? <p className="sa-wf-error">Error: {stage.error}</p> : null}
                </article>
                {index < stages.length - 1 && (
                  <div className={`sa-wf-connector sa-wf-connector--${stageTone}`} aria-hidden="true">
                    <ArrowRight size={15} />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      <div className="sa-dashboard-grid">
        <section className="sa-panel">
          <div className="sa-panel-head">
            <div>
              <p className="sa-panel-eyebrow">SUMMARY</p>
              <h3 className="sa-panel-title">Execution details</h3>
            </div>
          </div>
          <div className="sa-detail-list">
            <div className="sa-detail-row">
              <span>Selected run</span>
              <strong>{result?.id || result?.run_id || "None"}</strong>
            </div>
            <div className="sa-detail-row">
              <span>Run status</span>
              <strong>{hasRun ? String(runStatus).replaceAll("_", " ") : "No run"}</strong>
            </div>
            <div className="sa-detail-row">
              <span>Stages completed</span>
              <strong>{completedCount} / {stages.length}</strong>
            </div>
            <div className="sa-detail-row">
              <span>Agent status source</span>
              <strong>{result?.agent_statuses ? "Backend agent_statuses" : hasRun ? "Limited / not reported" : "—"}</strong>
            </div>
            <div className="sa-detail-row">
              <span>Created</span>
              <strong>{result?.created_at ? new Date(result.created_at).toLocaleString() : "—"}</strong>
            </div>
          </div>
        </section>

        <section className="sa-panel">
          <div className="sa-panel-head">
            <div>
              <p className="sa-panel-eyebrow">NOTES</p>
              <h3 className="sa-panel-title">Status transparency</h3>
            </div>
          </div>
          <div className="sa-note-box">
            <p>
              This view reflects execution data from the current run payload. Per-stage timestamps and internal logs are shown whenever provided by the backend.
            </p>
            {hasRun && result?.recommendation ? (
              <p className="sa-note-success">
                Final output is available. Open Precision Results for the full decision brief.
              </p>
            ) : null}
          </div>
          {hasRun && result?.recommendation && (
            <button type="button" className="sa-btn sa-btn-primary sa-mt" onClick={() => onNavigate("results")}>
              Open Precision Results
            </button>
          )}
        </section>
      </div>
    </div>
  );
}
