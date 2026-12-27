function List({ items, empty = "None recorded." }) {
  if (!items || items.length === 0) return <p className="report-muted">{empty}</p>;
  return <ul className="report-list">{items.map((item, i) => <li key={i}>{typeof item === "string" ? item : JSON.stringify(item)}</li>)}</ul>;
}

function Section({ label, title, children, className = "" }) {
  return (
    <section className={`report-block ${className}`.trim()}>
      <div className="report-block-head">
        {label ? <span className="step-label">{label}</span> : null}
        <h4>{title}</h4>
      </div>
      {children}
    </section>
  );
}

function RiskTable({ options }) {
  const rows = [];
  (options || []).forEach((opt) => {
    (opt.risks || []).forEach((r) => {
      const r2 = typeof r === "string" ? { risk: r } : r;
      rows.push({ option: opt.name, ...r2 });
    });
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
          <tr><th>Option</th>{criteria.map((c) => { const c2 = typeof c === "string" ? { name: c, weight: 0 } : c; return <th key={c2.name}>{c2.name} ({Math.round((c2.weight || 0) * 100)}%)</th>; })}<th>Weighted</th></tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.name}>
              <td>{row.name}</td>
              {criteria.map((c) => { const c2 = typeof c === "string" ? { name: c, weight: 0 } : c; return <td key={c2.name}>{row.scores?.[c2.name] ?? "-"}</td>; })}
              <td><strong>{row.weighted_score}</strong></td>
            </tr>
          ))}
        </tbody>
      </table>
      {matrix?.note ? <p className="report-muted report-note">{matrix.note}</p> : null}
    </div>
  );
}

function statusTone(status) {
  const s = String(status || "").toLowerCase();
  if (s === "completed") return "ok";
  if (s === "error") return "bad";
  if (s === "running") return "warn";
  return "warn";
}

export default function ReportDetails({ result }) {
  const report = result?.report || {};
  const agents = result?.agents || [];
  const statuses = result?.agent_statuses || [];
  const analysis = agents.find((a) => a.id === "analysis")?.structured || {};
  const decision = agents.find((a) => a.id === "decision")?.structured || {};
  const planning = agents.find((a) => a.id === "planning")?.structured || {};
  const matrix = analysis.decision_matrix;
  const options = analysis.options || [];
  const validation = result?.validation || [];
  const hasStructured = Object.keys(report).length > 0 || options.length > 0 || agents.length > 0;
  if (!hasStructured) return null;

  const scenarioUnderstanding = report.scenario_understanding || planning.scenario_summary || report.executive_summary;
  const problem = report.problem_identification || analysis.problem_statement || planning.problem_statement || planning.objective;
  const rootCauses = report.root_cause_analysis?.length ? report.root_cause_analysis : (analysis.root_causes || []);
  const immediateRisks = report.immediate_risks?.length ? report.immediate_risks : (analysis.immediate_risks || []);
  const longTermRisks = report.long_term_risks?.length ? report.long_term_risks : (analysis.long_term_risks || []);
  const tradeoffs = report.trade_offs?.length ? report.trade_offs : (decision.trade_offs || []);
  const expectedOutcomes = report.expected_outcomes?.length ? report.expected_outcomes : (decision.expected_outcomes || []);

  return (
    <section className="report-details" aria-label="AI decision-support report">
      <div className="report-head">
        <div>
          <span className="step-label">AI DECISION-SUPPORT REPORT</span>
          <h3>Coordinated multi-agent analysis</h3>
          <p className="report-subhead">Generated from the scenario using Planning, Research, Analysis, Decision, and Response agents. Facts and assumptions are shown separately.</p>
        </div>
        <div className="report-badges">
          <span className={`report-badge report-badge--${(result?.confidence || "medium").toLowerCase()}`}>Confidence: {result?.confidence || "medium"}</span>
          <span className={`report-badge report-badge--${(result?.decision_outcome || "final").includes("insufficient") || result?.decision_outcome === "conditional" ? "warn" : "ok"}`}>
            {String(result?.decision_outcome || "final").replaceAll("_", " ")}
          </span>
          <span className={`report-badge ${result?.status === "pending_review" ? "report-badge--warn" : "report-badge--ok"}`}>
            Human review: {result?.status === "pending_review" ? "Pending" : (result?.requires_approval || result?.approval_reason ? "Required" : "Not required")}
          </span>
        </div>
      </div>

      <div className="report-grid">
        <Section label="01" title="Scenario understanding">
          <p>{scenarioUnderstanding || "No scenario understanding was generated."}</p>
          {report.original_objective || planning.objective ? <p className="report-note"><span className="report-k">Primary objective:</span> {report.original_objective || planning.objective}</p> : null}
          {planning.stakeholders?.length ? <p className="report-note"><span className="report-k">Stakeholders:</span> {planning.stakeholders.join(", ")}</p> : null}
          {planning.deadline ? <p className="report-note"><span className="report-k">Deadline:</span> {planning.deadline}</p> : null}
          {planning.budget_amount != null ? <p className="report-note"><span className="report-k">Budget:</span> {planning.budget_amount} {planning.budget_currency || ""}</p> : null}
        </Section>
        <Section label="02" title="Problem identification">
          <p>{problem || "No problem statement was generated."}</p>
          {planning.constraints?.length ? <><p className="report-k">Constraints</p><List items={planning.constraints} /></> : null}
        </Section>
      </div>

      <div className="report-grid">
        <Section label="03" title="Root cause analysis">
          <List items={rootCauses} empty="No likely root causes were identified from the available information." />
          {analysis.dependencies?.length ? <><p className="report-k">Dependencies</p><List items={analysis.dependencies} /></> : null}
        </Section>
        <Section label="04" title="Risk assessment">
          {report.risk_assessment ? <p>{report.risk_assessment}</p> : null}
          <div className="report-split">
            <div><p className="report-k">Immediate risks</p><List items={immediateRisks} empty="None stated." /></div>
            <div><p className="report-k">Long-term risks</p><List items={longTermRisks} empty="None stated." /></div>
          </div>
        </Section>
      </div>

      <Section label="05" title="Agent execution">
        <div className="agent-exec-grid">
          {(statuses.length ? statuses : agents.map(a => ({ id: a.id, name: a.name, status: a.status || 'completed' }))).map((s) => {
            const agent = agents.find(a => a.id === s.id);
            return (
              <article key={s.id} className={`agent-exec-card agent-exec-card--${statusTone(s.status)}`}>
                <div className="agent-exec-top">
                  <strong>{s.name || s.id}</strong>
                  <span className={`report-badge report-badge--${statusTone(s.status) === 'ok' ? 'ok' : statusTone(s.status) === 'bad' ? 'bad' : 'warn'}`}>{s.status || 'unknown'}</span>
                </div>
                <p>{agent?.focus || "Part of the coordinated workflow."}</p>
                {s.message ? <p className="report-muted">{s.message}</p> : null}
              </article>
            );
          })}
        </div>
      </Section>

      <Section label="06" title="Possible solutions">
        {options.length === 0 ? <p className="report-muted">No structured alternatives were generated.</p> : (
          <div className="report-options">
            {options.map((opt, i) => (
              <article key={i} className="report-option">
                <div className="report-option-head">
                  <strong>{opt.name || `Option ${i + 1}`}</strong>
                  <span>{opt.confidence || "medium"} confidence</span>
                </div>
                {opt.description ? <p>{opt.description}</p> : null}
                <p><span className="report-k">Advantages:</span> {(opt.benefits || []).length ? opt.benefits.join("; ") : "None stated"}</p>
                <p><span className="report-k">Disadvantages:</span> {(opt.disadvantages || []).length ? opt.disadvantages.join("; ") : "None stated"}</p>
                <p><span className="report-k">Estimated cost:</span> {opt.estimated_cost || "Unknown"} {opt.cost_basis ? `(basis: ${opt.cost_basis})` : ""}</p>
                <p><span className="report-k">Time / feasibility:</span> {opt.time_required || "Unknown"} · {opt.feasibility || "Unknown"}</p>
                <p><span className="report-k">Expected impact:</span> {opt.expected_impact || "Not stated"}</p>
                {opt.prerequisites?.length ? <p><span className="report-k">Prerequisites:</span> {opt.prerequisites.join("; ")}</p> : null}
                {opt.dependencies?.length ? <p><span className="report-k">Dependencies:</span> {opt.dependencies.join("; ")}</p> : null}
                {opt.risks?.length ? <p><span className="report-k">Key risks:</span> {opt.risks.map(r => r.risk || r).filter(Boolean).join("; ")}</p> : null}
              </article>
            ))}
          </div>
        )}
      </Section>

      <Section label="07" title="Solution comparison">
        {report.alternatives_comparison ? <p>{report.alternatives_comparison}</p> : null}
        <Matrix matrix={matrix} />
        <RiskTable options={options} />
      </Section>

      <Section label="08" title="Recommended decision">
        <p className="report-recommendation">{report.final_recommendation || decision.decision || "No recommendation available."}</p>
        {report.decision_justification || decision.reason ? <p><span className="report-k">Why this option:</span> {report.decision_justification || decision.reason}</p> : null}
        {tradeoffs.length ? <><p className="report-k">Trade-offs</p><List items={tradeoffs} /></> : null}
        {report.rejected_alternatives?.length ? <><p className="report-k">Why not the others</p><List items={report.rejected_alternatives} /></> : null}
      </Section>

      <div className="report-grid">
        <Section label="09" title="Implementation roadmap">
          <List items={report.implementation_roadmap || decision.next_steps} empty="No roadmap generated." />
        </Section>
        <Section label="10" title="Expected outcomes & contingency">
          <List items={expectedOutcomes} empty="No expected outcomes stated." />
          <p className="report-k">Contingency plan</p>
          <List items={report.contingency_plan || decision.contingency_plan} empty="No contingency plan stated." />
          {decision.decision_triggers?.length ? <><p className="report-k">Reassess if</p><List items={decision.decision_triggers} /></> : null}
        </Section>
      </div>

      <Section label="11" title="Assumptions and missing information">
        <div className="report-split">
          <div><p className="report-k">Missing information</p><List items={report.missing_information || decision.missing_information} /></div>
          <div><p className="report-k">Assumptions / limitations</p><List items={report.assumptions_and_limitations || decision.assumptions || analysis.assumptions} /></div>
        </div>
        {report.human_review ? <p className="report-note"><span className="report-k">Human review:</span> {report.human_review}</p> : null}
        {report.final_conclusion ? <p className="report-note"><span className="report-k">Final conclusion:</span> {report.final_conclusion}</p> : null}
      </Section>

      <Section label="12" title="Implementation controls">
        {report.financial_and_operational_impact ? (
          <p><span className="report-k">Financial / operational impact:</span> {report.financial_and_operational_impact}</p>
        ) : null}
        {report.rollback_plan?.length ? <><p className="report-k">Rollback plan</p><List items={report.rollback_plan} /></> : null}
        {report.reassessment_triggers?.length ? <><p className="report-k">Reassessment triggers</p><List items={report.reassessment_triggers} /></> : null}
        {report.success_metrics?.length ? (
          <>
            <p className="report-k">Success metrics</p>
            <List items={report.success_metrics.map((metric) => (
              `${metric.metric}: baseline=${metric.baseline || "Not measured"}; target=${metric.target || "Not set"}; method=${metric.method || "To be defined"}; frequency=${metric.frequency || "To be defined"}; owner=${metric.owner || "Unassigned"}`
            ))} />
          </>
        ) : null}
        {report.agent_disagreements?.length ? <><p className="report-k">Unresolved agent disagreements</p><List items={report.agent_disagreements} /></> : null}
        {report.human_review_level ? <p className="report-note"><span className="report-k">Approval level:</span> {report.human_review_level}</p> : null}
      </Section>

      {validation.length > 0 ? (
        <details className="report-block report-validation">
          <summary>Validation notes ({validation.length})</summary>
          <ul className="report-list">{validation.map((v, i) => <li key={i}><strong>{v.agent}</strong> [{v.severity}] {v.field}: {v.issue}</li>)}</ul>
        </details>
      ) : null}
    </section>
  );
}
