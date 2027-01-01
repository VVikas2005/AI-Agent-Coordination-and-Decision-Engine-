import { useState } from "react";
import { ChevronDown, ChevronUp, ShieldAlert, CheckCircle2, Compass, Layers, ArrowRight } from "lucide-react";
import DecisionVisual from "../../DecisionVisual";
import BriefExport from "../../BriefExport";
import EvidencePanel from "../../EvidencePanel";
import ReportDetails from "../../ReportDetails";
import { Icon, getDecisionSummary, getRiskSummary } from "../../WorkspaceVisuals";

function fmtDate(value) {
  if (!value) return "—";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleString();
}

function splitPoints(text) {
  return String(text || "")
    .split(/\n+|(?<=[.!?])\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function getConsolidatedRootCauses(result) {
  const report = result?.report || {};
  const analysis = result?.agent_outputs?.analysis || {};
  const isEmpty = (v) => /^(none|n\/a|na|unknown|not applicable|null|-)\.?$/i.test(String(v || "").trim());
  const raw = [
    ...(Array.isArray(report.root_cause_analysis) ? report.root_cause_analysis : []),
    ...(Array.isArray(analysis.root_causes) ? analysis.root_causes : []),
  ];
  return Array.from(new Set(raw.map((item) => String(item || "").trim()).filter((item) => item && !isEmpty(item))));
}

export default function PrecisionResultsPage({ result, onNavigate }) {
  const [showDetailed, setShowDetailed] = useState(false);

  if (!result) {
    return (
      <div className="sa-page">
        <section className="sa-panel">
          <div className="sa-panel-head">
            <div>
              <p className="sa-panel-eyebrow">RESULTS</p>
              <h3 className="sa-panel-title">Precision Results</h3>
              <p className="sa-panel-sub">No result selected yet. Run a task or open one from history.</p>
            </div>
          </div>
          <div className="sa-empty-inline">
            <p>When a run completes, this page shows the Quick Decision View and Detailed Analysis.</p>
            <div className="sa-inline-actions">
              <button type="button" className="sa-btn sa-btn-primary" onClick={() => onNavigate("workspace")}>Go to AI Workspace</button>
              <button type="button" className="sa-btn sa-btn-secondary" onClick={() => onNavigate("history")}>Open History</button>
            </div>
          </div>
        </section>
      </div>
    );
  }

  const decision = getDecisionSummary(result) || {};
  const risk = getRiskSummary(result) || {};
  const report = result.report || {};
  const rootCauses = getConsolidatedRootCauses(result);

  const recRaw = decision.recommendation || result.recommendation || "No recommendation available.";
  const recPoints = splitPoints(recRaw);
  const [recHeadline, ...recBullets] = recPoints;

  const execSummary = [
    result.title || result.scenario ? `Scenario: ${String(result.title || result.scenario).slice(0, 140)}${String(result.title || result.scenario).length > 140 ? "…" : ""}` : null,
    recHeadline ? `Recommended Decision: ${recHeadline}` : null,
    decision.reason ? `Rationale: ${decision.reason}` : null,
    risk.level ? `Risk Profile: ${String(risk.level).toUpperCase()}${risk.assessment ? ` — ${splitPoints(risk.assessment)[0]}` : ""}` : null,
  ].filter(Boolean);

  const nextSteps = [
    ...(Array.isArray(report.implementation_roadmap) ? report.implementation_roadmap : []),
    ...(decision.next_step ? [decision.next_step] : []),
  ]
    .map((s) => String(s || "").trim())
    .filter(Boolean)
    .slice(0, 5);

  const riskTone =
    String(risk.level || "").toLowerCase().includes("high") || String(risk.level || "").toLowerCase().includes("critical")
      ? "danger"
      : String(risk.level || "").toLowerCase().includes("mod") || String(risk.level || "").toLowerCase().includes("med")
        ? "warning"
        : "success";

  return (
    <div className="sa-page">
      {/* QUICK DECISION VIEW (DEFAULT) */}
      <section className="sa-panel">
        <div className="sa-panel-head">
          <div>
            <p className="sa-panel-eyebrow">QUICK DECISION VIEW</p>
            <h3 className="sa-panel-title">{result.title || "Decision Brief"}</h3>
            <p className="sa-panel-sub">Executive-ready summary designed for 30-second review</p>
          </div>
          <div className="sa-panel-head-actions">
            <BriefExport result={result} />
          </div>
        </div>

        <div className="sa-results-meta-grid" style={{ marginBottom: "18px" }}>
          <div className="sa-meta-box">
            <span>Confidence</span>
            <strong>{result.confidence || "—"}</strong>
          </div>
          <div className="sa-meta-box">
            <span>Risk level</span>
            <strong className={`sa-pill sa-pill--${riskTone}`}>{risk.level || "—"}</strong>
          </div>
          <div className="sa-meta-box">
            <span>Human review</span>
            <strong>{result.requires_approval ? "Required" : "Not required"}</strong>
          </div>
          <div className="sa-meta-box">
            <span>Status</span>
            <strong>{String(result.status || "completed").replaceAll("_", " ")}</strong>
          </div>
          <div className="sa-meta-box">
            <span>Created</span>
            <strong>{fmtDate(result.created_at)}</strong>
          </div>
        </div>

        <DecisionVisual result={result} />

        <details style={{ marginBottom: "16px" }}>
        <summary>Read the written summary</summary>
        {/* 1. Executive Summary */}
        <div className="sa-recommendation-box" style={{ marginBottom: "16px" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "10px" }}>
            <Compass size={16} style={{ color: "var(--primary)" }} />
            <strong style={{ fontSize: "13px", letterSpacing: "0.04em", textTransform: "uppercase", color: "var(--primary)" }}>
              Executive Summary
            </strong>
          </div>
          <ul style={{ margin: 0, paddingLeft: "18px", display: "grid", gap: "6px", fontSize: "13.5px", lineHeight: 1.55, color: "var(--text)" }}>
            {execSummary.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        </div>

        {/* 2. Final Recommendation */}
        <div className="sa-recommendation-box" style={{ marginBottom: "16px" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "10px" }}>
            <CheckCircle2 size={16} style={{ color: "var(--success)" }} />
            <strong style={{ fontSize: "13px", letterSpacing: "0.04em", textTransform: "uppercase", color: "var(--success)" }}>
              Final Recommendation
            </strong>
          </div>
          <p className="sa-recommendation-text" style={{ fontWeight: 600 }}>
            {recHeadline || recRaw}
          </p>
          {recBullets.length > 0 && (
            <ul style={{ margin: "10px 0 0", paddingLeft: "18px", display: "grid", gap: "6px", fontSize: "13.5px", lineHeight: 1.55, color: "var(--text-muted)" }}>
              {recBullets.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          )}
        </div>

        {/* 3. Root Cause & Risk Indicators */}
        <div className="sa-dashboard-grid" style={{ marginBottom: "16px" }}>
          <div className="sa-recommendation-box">
            <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "10px" }}>
              <Layers size={16} style={{ color: "var(--primary)" }} />
              <strong style={{ fontSize: "13px", letterSpacing: "0.04em", textTransform: "uppercase", color: "var(--text)" }}>
                Root Cause Analysis
              </strong>
            </div>
            {rootCauses.length > 0 ? (
              <ul style={{ margin: 0, paddingLeft: "18px", display: "grid", gap: "6px", fontSize: "13px", lineHeight: 1.55, color: "var(--text-muted)" }}>
                {rootCauses.map((rc, i) => (
                  <li key={i}>{rc}</li>
                ))}
              </ul>
            ) : (
              <p style={{ margin: 0, fontSize: "13px", color: "var(--text-muted)" }}>
                The root cause cannot be determined from the available information.
              </p>
            )}
          </div>

          <div className="sa-recommendation-box">
            <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "10px" }}>
              <ShieldAlert size={16} style={{ color: "var(--warning)" }} />
              <strong style={{ fontSize: "13px", letterSpacing: "0.04em", textTransform: "uppercase", color: "var(--text)" }}>
                Risk Indicators
              </strong>
            </div>
            <p style={{ margin: 0, fontSize: "13px", lineHeight: 1.55, color: "var(--text-muted)" }}>
              {risk.assessment || "No material risk assessment was returned for this run."}
            </p>
          </div>
        </div>

        {/* 4. Top Actionable Next Steps */}
        {nextSteps.length > 0 && (
          <div className="sa-recommendation-box" style={{ marginBottom: "16px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "10px" }}>
              <ArrowRight size={16} style={{ color: "var(--primary)" }} />
              <strong style={{ fontSize: "13px", letterSpacing: "0.04em", textTransform: "uppercase", color: "var(--text)" }}>
                Top Actionable Next Steps
              </strong>
            </div>
            <ol style={{ margin: 0, paddingLeft: "18px", display: "grid", gap: "6px", fontSize: "13px", lineHeight: 1.55, color: "var(--text-muted)" }}>
              {nextSteps.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
          </div>
        )}

        </details>

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "12px", marginTop: "8px" }}>
          <button
            type="button"
            className="sa-btn sa-btn-primary"
            onClick={() => setShowDetailed((prev) => !prev)}
            aria-expanded={showDetailed}
          >
            {showDetailed ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
            <span>{showDetailed ? "Hide Detailed Analysis" : "View Detailed Analysis"}</span>
          </button>

          <div className="sa-inline-actions">
            <button type="button" className="sa-btn sa-btn-secondary" onClick={() => onNavigate("workflow")}>
              <Icon name="network" size={14} /> View workflow
            </button>
            <button type="button" className="sa-btn sa-btn-secondary" onClick={() => onNavigate("workspace")}>
              <Icon name="workspace" size={14} /> Back to workspace
            </button>
          </div>
        </div>
      </section>

      {/* DETAILED ANALYSIS (EXPANDABLE VIEW) */}
      {showDetailed && (
        <>
          <EvidencePanel evidence={result.evidence} />

          {result.report ? <ReportDetails result={result} /> : null}

          <section className="sa-panel">
            <div className="sa-panel-head">
              <div>
                <p className="sa-panel-eyebrow">EXECUTION METADATA</p>
                <h3 className="sa-panel-title">Run details</h3>
              </div>
            </div>
            <div className="sa-detail-list">
              <div className="sa-detail-row"><span>Model</span><strong>{result.model || "—"}</strong></div>
              <div className="sa-detail-row"><span>Review action</span><strong>{result.review_action || "—"}</strong></div>
              <div className="sa-detail-row"><span>Decision outcome</span><strong>{String(result.decision_outcome || "—").replaceAll("_", " ")}</strong></div>
              <div className="sa-detail-row"><span>Requires approval</span><strong>{typeof result.requires_approval === "boolean" ? (result.requires_approval ? "Yes" : "No") : "—"}</strong></div>
              <div className="sa-detail-row"><span>Run ID</span><strong className="sa-mono">{result.id || result.run_id || "—"}</strong></div>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
