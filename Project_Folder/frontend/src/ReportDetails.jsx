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

export default function ReportDetails({ result }) {
  const report = result?.report || {};
  const agents = result?.agents || [];
  const analysis = agents.find((a) => a.id === "analysis")?.structured || {};
  const decision = agents.find((a) => a.id === "decision")?.structured || {};
  const planning = agents.find((a) => a.id === "planning")?.structured || {};
  const validation = result?.validation || [];
  if (Object.keys(report).length === 0) return null;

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

      <Section label="05" title="Recommended decision">
        <p className="report-recommendation">{report.final_recommendation || decision.decision || "No recommendation available."}</p>
        {report.decision_justification || decision.reason ? <p><span className="report-k">Why this option:</span> {report.decision_justification || decision.reason}</p> : null}
        {tradeoffs.length ? <><p className="report-k">Trade-offs</p><List items={tradeoffs} /></> : null}
        {report.rejected_alternatives?.length ? <><p className="report-k">Why not the others</p><List items={report.rejected_alternatives} /></> : null}
      </Section>

      <Section label="06" title="Expected outcomes & contingency">
        <List items={expectedOutcomes} empty="No expected outcomes stated." />
        <p className="report-k">Contingency plan</p>
        <List items={report.contingency_plan || decision.contingency_plan} empty="No contingency plan stated." />
        {decision.decision_triggers?.length ? <><p className="report-k">Reassess if</p><List items={decision.decision_triggers} /></> : null}
      </Section>

      <Section label="07" title="Assumptions and missing information">
        <div className="report-split">
          <div><p className="report-k">Missing information</p><List items={report.missing_information || decision.missing_information} /></div>
          <div><p className="report-k">Assumptions / limitations</p><List items={report.assumptions_and_limitations || decision.assumptions || analysis.assumptions} /></div>
        </div>
        {report.human_review ? <p className="report-note"><span className="report-k">Human review:</span> {report.human_review}</p> : null}
        {report.final_conclusion ? <p className="report-note"><span className="report-k">Final conclusion:</span> {report.final_conclusion}</p> : null}
      </Section>

      <Section label="08" title="Implementation controls">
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
