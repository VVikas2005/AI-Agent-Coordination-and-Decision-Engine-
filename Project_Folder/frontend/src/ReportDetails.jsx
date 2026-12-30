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
  const planning = agents.find((a) => a.id === "planning")?.structured || {};
  if (Object.keys(report).length === 0) return null;

  const scenarioUnderstanding = report.scenario_understanding || planning.scenario_summary || report.executive_summary;
  const problem = report.problem_identification || analysis.problem_statement || planning.problem_statement || planning.objective;
  const isEmptyRoot = (v) => /^(none|n\/a|na|unknown|not applicable|null|-)\.?$/i.test(String(v || "").trim());
  const rawRootCauses = [
    ...(Array.isArray(report.root_cause_analysis) ? report.root_cause_analysis : []),
    ...(Array.isArray(analysis.root_causes) ? analysis.root_causes : []),
  ];
  const rootCauses = Array.from(
    new Set(rawRootCauses.map((item) => String(item || "").trim()).filter((item) => item && !isEmptyRoot(item)))
  );
  const immediateRisks = report.immediate_risks?.length ? report.immediate_risks : (analysis.immediate_risks || []);
  const longTermRisks = report.long_term_risks?.length ? report.long_term_risks : (analysis.long_term_risks || []);

  return (
    <section className="report-details" aria-label="AI decision-support report">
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
    </section>
  );
}
