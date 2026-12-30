import { useState } from "react";
import {
  Layers,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Plus,
  Compass,
  Search,
  BarChart2,
  Scale,
  Send,
  Sparkles,
  ThumbsUp,
  ThumbsDown,
} from "lucide-react";

const STAT_ICONS = {
  layers: Layers,
  checkCircle: CheckCircle2,
  clock: Clock,
  alert: AlertTriangle,
};

const AGENT_ICONS = [Compass, Search, BarChart2, Scale, Send];

function StatCard({ label, value, detail, icon, tone = "primary" }) {
  const StatIcon = STAT_ICONS[icon] || Layers;
  return (
    <article className={`sa-stat-card sa-stat-card--${tone}`}>
      <div className="sa-stat-top">
        <span className="sa-stat-label">{label}</span>
        <span className={`sa-stat-icon sa-stat-icon--${tone}`}>
          <StatIcon size={16} strokeWidth={2} />
        </span>
      </div>
      <div className="sa-stat-value">{value}</div>
      <p className="sa-stat-detail">{detail}</p>
    </article>
  );
}

export default function DashboardPage({
  currentUser,
  history,
  quality,
  qualityStatus,
  agents,
  backendStatus,
  onNavigate,
  onStartTask,
}) {
  const total = history.length;
  const completed = history.filter((r) => ["completed", "approved"].includes(String(r.status || "").toLowerCase())).length;
  const pending = history.filter((r) => ["running", "pending_review", "pending"].includes(String(r.status || "").toLowerCase())).length;
  const failed = history.filter((r) => ["failed", "error", "rejected"].includes(String(r.status || "").toLowerCase())).length;
  const agentList = agents?.length ? agents : [
    { name: "Planning Agent", focus: "Frames the decision" },
    { name: "Research Agent", focus: "Gathers evidence" },
    { name: "Analysis Agent", focus: "Compares options" },
    { name: "Decision Agent", focus: "Selects recommendation" },
    { name: "Response Generation Agent", focus: "Builds final brief" },
  ];

  const byDay = {};
  history.forEach((r) => {
    const d = r.created_at ? new Date(r.created_at) : null;
    if (!d || Number.isNaN(d.getTime())) return;
    const key = d.toLocaleDateString();
    byDay[key] = (byDay[key] || 0) + 1;
  });
  const trend = Object.entries(byDay).slice(0, 7).reverse();
  const maxTrend = Math.max(1, ...trend.map(([, v]) => v));

  const feedback = quality?.feedback || {};
  const reviews = quality?.reviews || {};
  const [fbVote, setFbVote] = useState(null);
  const [fbNote, setFbNote] = useState("");
  const [fbSaved, setFbSaved] = useState(false);

  return (
    <div className="sa-page">
      <section className="sa-welcome">
        <div>
          <p className="sa-eyebrow">ENTERPRISE AI DECISION PLATFORM</p>
          <h2 className="sa-welcome-title">Welcome back{currentUser?.username ? `, ${currentUser.username}` : ""}</h2>
          <p className="sa-welcome-copy">Coordinate multi-agent analysis, track workflow execution, and review decision-ready outputs from one workspace.</p>
        </div>
        <div className="sa-welcome-actions">
          <button type="button" className="sa-btn sa-btn-primary" onClick={onStartTask}>
            <Plus size={15} />
            <span>Start new task</span>
          </button>
          <button type="button" className="sa-btn sa-btn-secondary" onClick={() => onNavigate("history")}>
            View history
          </button>
        </div>
      </section>

      <section className="sa-stats-grid" aria-label="Task statistics">
        <StatCard label="Total tasks" value={total} detail="Saved runs in your history" icon="layers" tone="primary" />
        <StatCard label="Completed" value={completed} detail="Runs marked completed/approved" icon="checkCircle" tone="success" />
        <StatCard label="Pending / Running" value={pending} detail="Awaiting review or in progress" icon="clock" tone="warning" />
        <StatCard label="Failed" value={failed} detail="Runs with errors or rejection" icon="alert" tone="danger" />
      </section>

      <div className="sa-dashboard-grid">
        <section className="sa-panel">
          <div className="sa-panel-head">
            <div>
              <p className="sa-panel-eyebrow">EXECUTION</p>
              <h3 className="sa-panel-title">Task activity</h3>
            </div>
            <span className="sa-panel-meta">{total ? `${total} recorded` : "No data yet"}</span>
          </div>
          {trend.length > 0 ? (
            <div className="sa-trend">
              {trend.map(([day, value]) => (
                <div className="sa-trend-col" key={day}>
                  <div className="sa-trend-bar-wrap">
                    <div className="sa-trend-bar" style={{ height: `${Math.max(8, (value / maxTrend) * 100)}%` }} title={`${day}: ${value}`} />
                  </div>
                  <span className="sa-trend-label">{day.split("/").slice(0, 2).join("/")}</span>
                  <span className="sa-trend-value">{value}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="sa-empty-inline">
              <p>No task trend data yet. Run an analysis to see activity here.</p>
            </div>
          )}
          <div className="sa-mini-metrics">
            <div className="sa-mini-metric">
              <span className="sa-mini-metric-label">Feedback rate</span>
              <strong>{qualityStatus === "ready" && typeof feedback.feedback_rate === "number" ? `${feedback.feedback_rate.toFixed(1)}%` : "—"}</strong>
            </div>
            <div className="sa-mini-metric">
              <span className="sa-mini-metric-label">Approval rate</span>
              <strong>{qualityStatus === "ready" && typeof reviews.ai_approval_rate === "number" ? `${reviews.ai_approval_rate.toFixed(1)}%` : "—"}</strong>
            </div>
            <div className="sa-mini-metric">
              <span className="sa-mini-metric-label">Backend</span>
              <strong className={`sa-inline-status sa-inline-status--${backendStatus}`}>{backendStatus === "online" ? "Connected" : backendStatus === "checking" ? "Checking" : "Offline"}</strong>
            </div>
          </div>
        </section>

        <section className="sa-panel">
          <div className="sa-panel-head">
            <div>
              <p className="sa-panel-eyebrow">AGENTS</p>
              <h3 className="sa-panel-title">Agent overview</h3>
            </div>
            <button type="button" className="sa-link-btn" onClick={() => onNavigate("agents")}>View all</button>
          </div>
          <div className="sa-agent-overview-list">
            {agentList.slice(0, 5).map((agent, i) => {
              const AgentIcon = AGENT_ICONS[i] || Sparkles;
              return (
              <div className="sa-agent-overview-item" key={agent.name || i}>
                <div className="sa-agent-overview-icon"><AgentIcon size={15} /></div>
                <div className="sa-agent-overview-copy">
                  <strong>{agent.name}</strong>
                  <span>{agent.focus || "Part of the coordinated workflow"}</span>
                </div>
                <span className={`sa-pill sa-pill--${backendStatus === "online" ? "success" : "neutral"}`}>{backendStatus === "online" ? "Available" : "Configured"}</span>
              </div>
              );
            })}
          </div>
        </section>
      </div>

      <section className="sa-panel">
        <div className="sa-panel-head">
          <div>
            <p className="sa-panel-eyebrow">FEEDBACK</p>
            <h3 className="sa-panel-title">Decision &amp; platform feedback</h3>
          </div>
          {fbSaved && <span className="sa-pill sa-pill--success">Thank you for your feedback</span>}
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "12px", alignItems: "center", marginBottom: "12px" }}>
          <button
            type="button"
            className={`sa-btn ${fbVote === true ? "sa-btn-primary" : "sa-btn-secondary"}`}
            onClick={() => { setFbVote(true); setFbSaved(false); }}
          >
            <ThumbsUp size={14} />
            <span>Helpful</span>
          </button>
          <button
            type="button"
            className={`sa-btn ${fbVote === false ? "sa-btn-primary" : "sa-btn-secondary"}`}
            onClick={() => { setFbVote(false); setFbSaved(false); }}
          >
            <ThumbsDown size={14} />
            <span>Needs improvement</span>
          </button>
          <span style={{ fontSize: "12.5px", color: "var(--text-muted)", marginLeft: "auto" }}>
            Feedback rate: <strong>{qualityStatus === "ready" && typeof feedback.feedback_rate === "number" ? `${feedback.feedback_rate.toFixed(1)}%` : "—"}</strong>
          </span>
        </div>
        <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
          <input
            type="text"
            value={fbNote}
            onChange={(e) => { setFbNote(e.target.value); setFbSaved(false); }}
            placeholder="Share a quick note on decision quality or UI experience..."
            style={{
              flex: 1,
              minWidth: "240px",
              padding: "9px 12px",
              borderRadius: "var(--radius-sm)",
              border: "1px solid var(--border)",
              background: "var(--input-bg)",
              color: "var(--text)",
              fontSize: "13px",
            }}
          />
          <button
            type="button"
            className="sa-btn sa-btn-primary"
            disabled={fbVote === null && !fbNote.trim()}
            onClick={() => { setFbSaved(true); setFbNote(""); }}
          >
            Submit feedback
          </button>
        </div>
      </section>
    </div>
  );
}
