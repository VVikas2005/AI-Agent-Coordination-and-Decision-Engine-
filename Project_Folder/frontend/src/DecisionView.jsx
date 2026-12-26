import { agentsMentioning, level, LEVELS, list, recordedConfidence, REVIEW_STATUS, text } from "./decisionData";
import { getExecutiveSections } from "./WorkspaceVisuals";
import "./DecisionView.css";

const when = (value) => (value ? new Date(value).toLocaleString() : "");
const words = (value) => String(value).replaceAll("_", " ");
const ACTIONS = {
  approve_ai: "Approved the AI draft",
  edit_approve: "Edited and approved",
  manual: "Replaced with a manual recommendation",
};

function Items({ title, items }) {
  if (!items.length) return null;
  return (
    <>
      <h3>{title}</h3>
      <ul>{items.map((item, i) => <li key={i}>{item}</li>)}</ul>
    </>
  );
}

function Meter({ label, value }) {
  const known = level(value);
  return (
    <div className="di-meter">
      <span>{label}</span>
      <span className={`di-steps di-steps--${known}`} aria-hidden="true">
        {LEVELS.map((step, i) => <i key={step} className={i <= LEVELS.indexOf(known) ? "is-on" : ""} />)}
      </span>
      <strong>{known || "Not recorded"}</strong>
    </div>
  );
}

// What each agent's structured output says it concluded.
function highlights({ id, structured: s = {} }) {
  if (id === "planning") return list(s.objective || s.scenario_summary);
  if (id === "research") return list(s.research_findings).slice(0, 3);
  if (id === "analysis") return list(s.options).map((name) => `Option considered: ${name}`);
  if (id === "decision") return list(s.decision || s.selected_option);
  return [];
}

function Explanation({ run }) {
  const agents = run.agents || [];
  const decision = agents.find((a) => a.id === "decision")?.structured || {};
  const report = run.report || {};
  const rejected = list(report.rejected_alternatives).length
    ? list(report.rejected_alternatives)
    : (decision.alternatives_considered || [])
        .filter((a) => a?.name)
        .map((a) => [a.name, a.reason_not_selected].filter(Boolean).join(": "));
  const reason = text(report.decision_justification || decision.reason || "");

  return (
    <section className="dash-card">
      <h2>Why this decision</h2>
      <p>{reason || "No reasoning was recorded for this decision."}</p>
      <Items title="Trade-offs" items={list(report.trade_offs?.length ? report.trade_offs : decision.trade_offs)} />
      <Items title="Alternatives not chosen" items={rejected} />
      <h3>Contributing agents</h3>
      {!agents.length && <p>No agent outputs are available.</p>}
      {agents.map((agent) => {
        const status = run.agent_statuses?.find((s) => s.id === agent.id)?.status || agent.status || "unknown";
        return (
          <details key={agent.id}>
            <summary>
              <strong>{agent.name}</strong>
              <span className={`agent-state agent-state--${status === "completed" ? "completed" : status === "error" ? "failed" : "pending"}`}>
                {status}
              </span>
            </summary>
            <p>{agent.focus}</p>
            <ul>{highlights(agent).map((item, i) => <li key={i}>{item}</li>)}</ul>
            {agent.error && <p className="dash-note--error">{agent.error}</p>}
            {agent.analysis && <pre tabIndex={0}>{agent.analysis}</pre>}
          </details>
        );
      })}
    </section>
  );
}

function Evidence({ run }) {
  const e = run.evidence || {};
  const items = e.items || [];
  const claimed = new Set(items.map((item) => item.claim));
  const groups = [
    ["Research findings", e.research_findings],
    ["Facts", e.facts?.filter((c) => !claimed.has(c))],
    ["Assumptions", e.assumptions?.filter((c) => !claimed.has(c))],
    ["Constraints", e.constraints],
    ["Missing information", e.missing],
    ["Contradictions", e.contradictions],
    ["Sources", e.sources],
  ].filter(([, values]) => values?.length);

  const row = (claim, item, i) => {
    const found = agentsMentioning(claim, run.agents);
    return (
      <li key={item?.id || i}>
        {claim}
        <small>
          {item && <span>{words(item.status).toLowerCase()}</span>}
          {item?.origin && <span>Origin: {item.origin}</span>}
          {item?.source && <span>Source: {item.source}</span>}
          {item && <span>Independent check: {item.independent_verification}</span>}
          {item?.agent && <span>Agent: {item.agent}</span>}
          {found.length > 0 && <span className="di-found">Appears in {found.join(", ")}</span>}
        </small>
      </li>
    );
  };

  return (
    <section className="dash-card">
      <h2>Evidence and sources</h2>
      {!items.length && !groups.length && <p>No evidence was recorded for this decision.</p>}
      {items.length > 0 && <ul>{items.map((item, i) => row(item.claim, item, i))}</ul>}
      {groups.map(([title, values]) => (
        <div key={title}>
          <h3>{title}</h3>
          <ul>{values.map((claim, i) => row(claim, null, i))}</ul>
        </div>
      ))}
      {run.memory_matches?.length > 0 && (
        <Items
          title="Past approved runs used as context"
          items={run.memory_matches.map((m) => `${m.run_id}: ${m.why || m.recommendation}`)}
        />
      )}
    </section>
  );
}

function Confidence({ run }) {
  const overall = recordedConfidence(run);
  const a = overall ? run.confidence_assessment : null;
  const matrix = run.agents?.find((x) => x.id === "analysis")?.structured?.decision_matrix;
  const scored = (matrix?.rows || []).filter((row) => Number.isFinite(row.weighted_score));
  const top = Math.max(0, ...scored.map((row) => row.weighted_score));
  const issues = run.validation || [];

  return (
    <section className="dash-card">
      <h2>Confidence and evaluation</h2>
      <Meter label="Overall confidence" value={overall} />
      {a && <Meter label="Evidence confidence" value={a.evidence_confidence} />}
      {a && <Meter label="Direction confidence" value={a.direction_confidence} />}
      <Items title="Basis" items={a?.basis || []} />
      {scored.length > 0 && (
        <>
          <h3>Weighted option scores</h3>
          {scored.map((row) => (
            <div className="di-meter" key={row.name}>
              <span>{row.name}</span>
              <progress max={top || 1} value={row.weighted_score} aria-label={`${row.name} score`} />
              <strong>{row.weighted_score}</strong>
            </div>
          ))}
          {matrix.note && <p>{matrix.note}</p>}
        </>
      )}
      <Items title={`Validation notes (${issues.length})`}
        items={issues.map((v) => [v.severity, v.agent, v.issue].filter(Boolean).join(": "))} />
    </section>
  );
}

export function DecisionAnalysis({ run }) {
  return (
    <div className="dash di">
      <Explanation run={run} />
      <Confidence run={run} />
      <Evidence run={run} />
    </div>
  );
}

export default function DecisionView({ run }) {
  const status = run.status || "approved";
  const meta = REVIEW_STATUS[status] || { label: words(status), tone: "pending" };
  const approved = status === "approved";
  const manual = run.review_action === "manual";
  // The stored recommendation is the whole report; lead with its short form when unedited.
  const full = String(run.recommendation || "").replaceAll("**", "").trim();
  const short = !run.review_action || run.review_action === "approve_ai" ? text(run.report?.final_recommendation || "") : "";
  const { findings, nextActions } = getExecutiveSections(approved ? run : null);
  const outcome = approved && !manual && recordedConfidence(run) ? run.decision_outcome : null;

  return (
    <div className="di">
      <section className="dash-card">
        <h2>Decision</h2>
        <span className={`agent-state agent-state--${meta.tone}`}>{meta.label}</span>
        {outcome && <p>Outcome: <strong>{words(outcome)}</strong></p>}
        {!approved && <p className="di-decision">The recommendation is withheld until an administrator approves it.</p>}
        {approved && short && <p className="di-decision">{short}</p>}
        {approved && short && full !== short && (
          <details>
            <summary>Full recommendation</summary>
            <p className="di-full">{full}</p>
          </details>
        )}
        {approved && !short && <p className="di-full">{full || "No recommendation recorded."}</p>}
        <p className="di-muted">{run.scenario}</p>
        <Items title="Important findings" items={findings} />
        <Items title="Recommended next actions" items={nextActions} />
      </section>

      <section className="dash-card">
        <h2>Review</h2>
        {run.approval_reason && <p>Review reason: {run.approval_reason}</p>}
        <ol>
          {run.created_at && <li>Submitted <small>{when(run.created_at)}</small></li>}
          {run.review_action || run.reviewed_at || run.reviewed_by_username ? (
            <li>
              {ACTIONS[run.review_action] || meta.label}
              {run.reviewed_by_username && ` by ${run.reviewed_by_username}`}
              <small>{when(run.reviewed_at)}</small>
            </li>
          ) : (
            <li>{approved ? "Published without administrator review" : meta.label}</li>
          )}
        </ol>
        {run.review_note && <p>Reviewer note: {run.review_note}</p>}
        {run.feedback && (
          <p>
            Your feedback: {[
              run.feedback.helpful === true && "helpful",
              run.feedback.helpful === false && "not helpful",
              run.feedback.outcome && words(run.feedback.outcome),
              run.feedback.note,
            ].filter(Boolean).join(", ") || "none"}
          </p>
        )}
      </section>

      {approved && manual && (
        <p className="dash-card">
          An administrator wrote this recommendation, so the AI reasoning, evidence and confidence are not shown.
        </p>
      )}
      {approved && !manual && (
        <>
          {run.review_action === "edit_approve" && (
            <p className="dash-card">
              The published text was edited by an administrator. The analysis below describes the original AI draft.
            </p>
          )}
          <DecisionAnalysis run={run} />
        </>
      )}
    </div>
  );
}
