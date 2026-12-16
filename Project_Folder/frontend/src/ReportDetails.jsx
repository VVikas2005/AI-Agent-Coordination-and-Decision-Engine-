function List({ items, empty = "None recorded." }) {
  if (!items || items.length === 0) return <p className="report-muted">{empty}</p>;
  return <ul className="report-list">{items.map((item, i) => <li key={i}>{typeof item === "string" ? item : JSON.stringify(item)}</li>)}</ul>;
}

function RiskTable({ options }) {
  const rows = [];
  (options || []).forEach((opt) => {
    (opt.risks || []).forEach((r) => rows.push({ option: opt.name, ...r }));
  });
  if (rows.length === 0) return <p className="report-muted">No structured risks recorded.</p>;
  return (
    <div className="report-table-wrap">
      <table className="report-table">
        <thead><tr><th>Option</th><th>Risk</th><th>Likelihood</th><th>Impact</th><th>Severity</th><th>Mitigation</th></tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td>{r.option}</td><td>{r.risk || r.description || ""}</td><td>{r.likelihood || ""}</td><td>{r.impact || ""}</td><td>{r.severity || ""}</td><td>{r.mitigation || "Not stated"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Matrix({ matrix }) {
  const rows = matrix?.rows || [];
  const criteria = matrix?.criteria || [];
  if (rows.length === 0) return <p className="report-muted">No decision matrix available.</p>;
  return (
    <div className="report-table-wrap">
      <table className="report-table">
        <thead>
          <tr><th>Option</th>{criteria.map((c) => <th key={c.name}>{c.name} ({Math.round((c.weight || 0) * 100)}%)</th>)}<th>Weighted</th></tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.name}>
              <td>{row.name}</td>
              {criteria.map((c) => <td key={c.name}>{row.scores?.[c.name] ?? "-"}</td>)}
              <td><strong>{row.weighted_score}</strong></td>
            </tr>
          ))}
        </tbody>
      </table>
      {matrix?.note ? <p className="report-muted report-note">{matrix.note}</p> : null}
    </div>
  );
}

export default function ReportDetails({ result }) {
  const report = result?.report || {};
  const agents = result?.agents || [];
  const analysis = agents.find((a) => a.id === "analysis")?.structured || {};
  const decision = agents.find((a) => a.id === "decision")?.structured || {};
  const planning = agents.find((a) => a.id === "planning")?.structured || {};
  const matrix = analysis.decision_matrix;
  const options = analysis.options || [];
  const validation = result?.validation || [];
  const hasStructured = Object.keys(report).length > 0 || options.length > 0;

  if (!hasStructured) return null;

  return (
    <section className="report-details" aria-label="Structured decision report">
      <div className="report-head">
        <div>
          <span className="step-label">FULL DECISION REPORT</span>
          <h3>Coordinated agent report</h3>
        </div>
        <div className="report-badges">
          <span className={`report-badge report-badge--${(result?.confidence || "medium").toLowerCase()}`}>Confidence: {result?.confidence || "medium"}</span>
          <span className={`report-badge report-badge--${(result?.decision_outcome || "final").includes("insufficient") ? "warn" : (result?.decision_outcome === "conditional" ? "warn" : "ok")}`}>
            {String(result?.decision_outcome || "final").replaceAll("_", " ")}
          </span>
          <span className={`report-badge ${result?.status === "pending_review" ? "report-badge--warn" : "report-badge--ok"}`}>
            Human review: {result?.status === "pending_review" ? "Pending" : (result?.requires_approval || result?.approval_reason || decision?.human_review_required ? "Approved" : "NO")}
          </span>
        </div>
      </div>

      {report.executive_summary ? <div className="report-block"><h4>Executive summary</h4><p>{report.executive_summary}</p></div> : null}
      {report.original_objective || planning.objective ? <div className="report-block"><h4>Original objective</h4><p>{report.original_objective || planning.objective}</p></div> : null}

      <div className="report-grid">
        <div className="report-block"><h4>Missing information</h4><List items={report.missing_information || decision.missing_information} /></div>
        <div className="report-block"><h4>Assumptions / limitations</h4><List items={report.assumptions_and_limitations || decision.assumptions} /></div>
      </div>

      {options.length > 0 ? (
        <div className="report-block">
          <h4>Alternatives compared</h4>
          <div className="report-options">
            {options.map((opt, i) => (
              <article key={i} className="report-option">
                <div className="report-option-head"><strong>{opt.name}</strong><span>{opt.confidence || "medium"} confidence</span></div>
                {opt.description ? <p>{opt.description}</p> : null}
                <p><span className="report-k">Benefits:</span> {(opt.benefits || []).join("; ") || "None stated"}</p>
                <p><span className="report-k">Disadvantages:</span> {(opt.disadvantages || []).join("; ") || "None stated"}</p>
                <p><span className="report-k">Cost:</span> {opt.estimated_cost || "Unknown"} {opt.cost_basis ? `(basis: ${opt.cost_basis})` : ""}</p>
                <p><span className="report-k">Feasibility:</span> {opt.feasibility || "Unknown"}{opt.time_required ? ` · Time: ${opt.time_required}` : ""}</p>
                {opt.prerequisites?.length ? <p><span className="report-k">Prerequisites:</span> {opt.prerequisites.join("; ")}</p> : null}
              </article>
            ))}
          </div>
        </div>
      ) : null}

      <div className="report-block"><h4>Decision matrix</h4><Matrix matrix={matrix} /></div>
      <div className="report-block"><h4>Risk assessment</h4><RiskTable options={options} /></div>

      <div className="report-grid">
        <div className="report-block"><h4>Implementation roadmap</h4><List items={report.implementation_roadmap || decision.next_steps} /></div>
        <div className="report-block"><h4>Contingency plan</h4><List items={report.contingency_plan || decision.contingency_plan} /></div>
      </div>

      {(decision.decision_triggers?.length || 0) > 0 ? <div className="report-block"><h4>Decision triggers (reassess if)</h4><List items={decision.decision_triggers} /></div> : null}
      {report.rejected_alternatives?.length ? <div className="report-block"><h4>Rejected alternatives</h4><List items={report.rejected_alternatives} /></div> : null}
      {report.human_review ? <div className="report-block"><h4>Human review</h4><p>{report.human_review}</p></div> : null}
      {report.final_conclusion ? <div className="report-block"><h4>Final conclusion</h4><p>{report.final_conclusion}</p></div> : null}

      {validation.length > 0 ? (
        <details className="report-block report-validation">
          <summary>Validation notes ({validation.length})</summary>
          <ul className="report-list">{validation.map((v, i) => <li key={i}><strong>{v.agent}</strong> [{v.severity}] {v.field}: {v.issue}</li>)}</ul>
        </details>
      ) : null}
    </section>
  );
}
