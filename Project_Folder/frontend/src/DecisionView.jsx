import { useEffect, useState } from "react";
import { apiRequest } from "./api";
import { ACTION_LABELS, assessEvidence, compare, findDisagreements, isPublished, releasable, traceClaims, agentsMentioning, level, LEVELS, list, recordedConfidence, statusMeta, text, withheldNotice } from "./decisionData";
import LoadError from "./LoadError";
import VersionCompare from "./VersionCompare";
import { getExecutiveSections } from "./WorkspaceVisuals";
import "./DecisionView.css";

const when = (value) => (value ? new Date(value).toLocaleString() : "");
const words = (value) => String(value).replaceAll("_", " ");
const ACTIONS = {
  approve_ai: "Approved the AI draft",
  edit_approve: "Edited and approved",
  manual: "Replaced with a manual recommendation",
};
const UNREVIEWED_ACTION = {
  rejected: "Rejected",
  needs_clarification: "Clarification requested",
  pending_review: "Waiting for review again; last reviewer activity",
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
      <li key={item?.id || i} id={item ? `ev-${item.id}` : undefined} tabIndex={item ? -1 : undefined}>
        {item && <b>{item.id} </b>}{claim}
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
  const check = assessEvidence(run);
  const a = overall ? run.confidence_assessment : null;
  const matrix = run.agents?.find((x) => x.id === "analysis")?.structured?.decision_matrix;
  const scored = (matrix?.rows || []).filter((row) => Number.isFinite(row.weighted_score));
  const top = Math.max(0, ...scored.map((row) => row.weighted_score));
  const issues = run.validation || [];

  return (
    <section className="dash-card">
      <h2>Confidence and evaluation</h2>
      <Meter label="Evidence check" value={check.level} />
      <Items title="Why this level" items={check.reasons} />
      <p className="di-muted">Based on recorded evidence and agent results. The values below are reported by the AI and may include backend defaults.</p>
      <Meter label="AI-reported confidence" value={overall} />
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

function Trace({ run }) {
  const { rows, unmatched } = traceClaims(run);
  const conflicts = findDisagreements(run);
  const unverified = (run.evidence?.items || []).filter((i) => i.status !== "VERIFIED");
  const jump = (id) => {
    const el = document.getElementById(`ev-${id}`);
    el?.scrollIntoView({ block: "center" });
    el?.focus();
  };
  return (
    <>
      <section className="dash-card">
        <h2>Traceability</h2>
        {!rows.length && <p>No decision statements were recorded.</p>}
        <ul>
          {rows.map((row, i) => (
            <li key={i}>
              <strong>{row.kind}:</strong> {row.value}
              <small>Agent: {row.agents.join(", ") || "not identified"}</small>
              <small>
                {!row.evidence.length && "No linked evidence"}
                {row.evidence.map((e) => (
                  <button type="button" className="di-link" key={e.id} onClick={() => jump(e.id)}>
                    {e.id}, {e.source || e.origin || "source not recorded"}
                  </button>
                ))}
              </small>
            </li>
          ))}
        </ul>
        <Items title="Cited as support but not in the evidence list" items={unmatched} />
        <Items title="Missing information" items={list(run.evidence?.missing)} />
        <p>{unverified.length} evidence items are not independently verified.</p>
      </section>
      <section className="dash-card">
        <h2>Agent disagreements</h2>
        {!conflicts.length && <p>No conflicts found by the structured checks. This does not prove the agents agree.</p>}
        <Items title="Conflicting findings" items={conflicts} />
      </section>
    </>
  );
}

function History({ run, runs, token }) {
  const [events, setEvents] = useState({ data: null, error: "" });
  const [attempt, setAttempt] = useState(0);
  const related = runs.filter((r) => r.run_id !== run.run_id && r.scenario === run.scenario);
  const others = runs.filter((r) => r.run_id !== run.run_id && r.status === "published" && r.review_action !== "manual");
  const earlier = others.find((r) => r.scenario === run.scenario && r.created_at < run.created_at);
  const [otherId, setOtherId] = useState(earlier?.run_id || "");
  const [other, setOther] = useState({});

  useEffect(() => {
    let current = true;
    apiRequest(`/api/scenarios/progress/${encodeURIComponent(run.run_id)}`, token)
      .then((data) => current && setEvents({ data: data.events || [], error: "" }))
      .catch((e) => current && setEvents({ data: [], error: e.message }));
    return () => { current = false; };
  }, [run.run_id, token, attempt]);

  useEffect(() => {
    if (!otherId) return undefined;
    let current = true;
    apiRequest(`/api/runs/${encodeURIComponent(otherId)}`, token)
      .then((data) => current && setOther({ id: otherId, data }))
      .catch((e) => current && setOther({ id: otherId, error: e.message }));
    return () => { current = false; };
  }, [otherId, token]);

  const ready = otherId && other.id === otherId;
  // Order by date so "added" always means present in the newer run.
  const [before, after] = ready && other.data && other.data.created_at > run.created_at ? [run, other.data] : [other.data, run];

  return (
    <>
      {releasable(run) && (
        <section className="dash-card">
          <h2>Compare decisions</h2>
          <label className="di-filter">
            Compare with
            <select value={otherId} onChange={(e) => setOtherId(e.target.value)}>
              <option value="">Choose a decision</option>
              {others.map((r) => <option key={r.run_id} value={r.run_id}>{when(r.created_at)}: {r.scenario.slice(0, 60)}</option>)}
            </select>
          </label>
          {otherId && !ready && <p role="status">Loading comparison…</p>}
          {ready && other.error && <p role="alert">{other.error}</p>}
          {ready && other.data && !releasable(other.data) && <p>That decision is not available for comparison.</p>}
          {ready && other.data && releasable(other.data) && (
            <>
              <p>Changes from {when(before.created_at)} to {when(after.created_at)}. Matching uses exact wording.</p>
              {compare(before, after).map((part) => (
                <div key={part.title}>
                  <h3>{part.title}</h3>
                  {!part.added.length && !part.removed.length && <p>No recorded change.</p>}
                  <ul>
                    {part.added.map((v) => <li key={`a${v}`}>Added: {v}</li>)}
                    {part.removed.map((v) => <li key={`r${v}`}>Removed: {v}</li>)}
                  </ul>
                </div>
              ))}
            </>
          )}
        </section>
      )}
      <section className="dash-card">
        <h2>History</h2>
        <Items title="Other runs of this scenario" items={related.map((r) => `${when(r.created_at)}: ${statusMeta(r.status).label}`)} />
        <h3>Execution events</h3>
        {!events.data && <p role="status">Loading history…</p>}
        {events.error && (
          <LoadError message={`Could not load execution history: ${events.error}`}
            onRetry={() => { setEvents({ data: null, error: "" }); setAttempt(attempt + 1); }} />
        )}
        {events.data && !events.error && !events.data.length && <p>No execution events were recorded.</p>}
        <ol>
          {(events.data || []).map((e, i) => (
            <li key={i}>{words(e.type)}: {words(e.node)}{e.detail && ` (${e.detail})`}<small> {when(e.at)}</small></li>
          ))}
        </ol>
      </section>
    </>
  );
}

const claims = (version) => (version?.evidence?.items || []).map((item) => item.claim);

const AUDIT_FILTERS = {
  all: ["All activity", () => true],
  status: ["Status changes", (entry) => entry.action !== "comment"],
  comment: ["Comments only", (entry) => entry.action === "comment"],
};

// Comments, versions and audit trail exactly as the API returned them.
export function ReviewRecord({ record }) {
  const { comments = [], versions = [], audit_log: audit = [] } = record;
  const [filter, setFilter] = useState("all");
  const [newestFirst, setNewestFirst] = useState(false);
  const entries = audit.filter(AUDIT_FILTERS[filter][1]);
  if (newestFirst) entries.reverse();
  return (
    <div className="review-record">
      <h3>Comments ({comments.length})</h3>
      {!comments.length && <p>No comments yet.</p>}
      <ul className="comment-thread">
        {comments.map((c) => (
          <li key={c.id} className={`comment comment--${c.author_role === "user" ? "user" : "admin"}`}>
            <span className="audit-trail-top">
              <strong>{ACTION_LABELS[c.kind] || c.kind}</strong>
              <span>
                {c.author_username} ({c.author_role === "user" ? "submitter" : "reviewer"}) · {when(c.created_at)}
              </span>
            </span>
            {!c.shared && <span className="comment-internal">Internal, hidden from the submitter</span>}
            <p>{c.body}</p>
          </li>
        ))}
      </ul>
      <h3>Versions ({versions.length})</h3>
      {!versions.length && <p>Versions are shown while the decision is published.</p>}
      <VersionCompare versions={versions} />
      {versions.map((v, i) => {
        const previous = versions[i - 1];
        const added = claims(v).filter((c) => !claims(previous).includes(c));
        const removed = claims(previous).filter((c) => !claims(v).includes(c));
        return (
          <details key={v.version}>
            <summary>
              Version {v.version}: {ACTION_LABELS[v.action] || v.action}, {statusMeta(v.status).label}
              <small> {v.actor_username} {when(v.created_at)}{v.reconstructed ? " (rebuilt from an older record)" : ""}</small>
            </summary>
            {previous && previous.recommendation === v.recommendation
              ? <p>Recommendation unchanged.</p>
              : <pre tabIndex={0}>{v.recommendation}</pre>}
            {!previous && <p>{claims(v).length} evidence items.</p>}
            {previous && !added.length && !removed.length && <p>Evidence unchanged.</p>}
            <ul>
              {previous && added.map((c) => <li key={`a${c}`}>Evidence added: {c}</li>)}
              {removed.map((c) => <li key={`r${c}`}>Evidence removed: {c}</li>)}
            </ul>
          </details>
        );
      })}
      <h3>Audit trail ({audit.length})</h3>
      {audit.length > 1 && (
        <div className="audit-controls">
          <label>
            Show
            <select value={filter} onChange={(e) => setFilter(e.target.value)}>
              {Object.entries(AUDIT_FILTERS).map(([id, [label]]) => <option key={id} value={id}>{label}</option>)}
            </select>
          </label>
          <button type="button" className="di-link" onClick={() => setNewestFirst(!newestFirst)}>
            {newestFirst ? "Newest first" : "Oldest first"}
          </button>
        </div>
      )}
      {audit.length > 0 && !entries.length && <p>No activity of this kind.</p>}
      <ol className="audit-trail-list">
        {entries.map((entry, i) => (
          <li key={`${entry.timestamp}-${entry.action}-${i}`}>
            <span className="audit-trail-top">
              <strong>{ACTION_LABELS[entry.action] || entry.action}</strong>
              <span>{entry.actor_username || "system"} · {when(entry.timestamp)}</span>
            </span>
            {entry.from_status !== entry.to_status && (
              <span className="audit-trail-transition">
                {entry.from_status ? `${statusMeta(entry.from_status).label} → ` : ""}
                {statusMeta(entry.to_status).label}
              </span>
            )}
            {entry.reason && <p>{entry.action === "comment" ? "Comment" : "Reason"}: {entry.reason}</p>}
          </li>
        ))}
      </ol>
    </div>
  );
}

// The owner's view of the review, including the answer to a clarification request.
function ReviewThread({ run, token, onChanged }) {
  const [state, setState] = useState({ record: null, error: "" });
  const [sendError, setSendError] = useState("");
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const path = `/api/scenarios/${encodeURIComponent(run.id)}`;

  useEffect(() => {
    let current = true;
    apiRequest(`${path}/review`, token)
      .then((record) => current && setState({ record, error: "" }))
      .catch((e) => current && setState((s) => ({ record: s.record, error: e.message })));
    return () => { current = false; };
  }, [path, token, run.status, run.reviewed_at, attempt]);

  async function send(event) {
    event.preventDefault();
    setBusy(true);
    setSendError("");
    try {
      const record = await apiRequest(`${path}/clarification`, token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ response: answer.trim() }),
      });
      setState({ record, error: "" });
      setAnswer("");
      onChanged?.();
    } catch (e) {
      // The typed answer is kept so it can be sent again.
      setSendError(e.message);
      if (e.status === 409) onChanged?.();
    } finally {
      setBusy(false);
    }
  }

  const question = state.record?.comments?.filter((c) => c.kind === "clarification_request").at(-1);

  return (
    <section className="dash-card">
      <h2>Review record</h2>
      {state.error && (
        <LoadError message={`Could not load the review record: ${state.error}`} onRetry={() => setAttempt(attempt + 1)} />
      )}
      {sendError && <p className="dash-note dash-note--error" role="alert">Your answer was not sent: {sendError}</p>}
      {run.status === "needs_clarification" && (
        <form className="di-reply" onSubmit={send}>
          {question && <p className="clarification-question"><strong>Reviewer asks:</strong> {question.body}</p>}
          <label>
            Your answer to the reviewer
            <textarea rows={3} maxLength={2000} value={answer} onChange={(e) => setAnswer(e.target.value)} />
          </label>
          <small>{answer.length} / 2000</small>
          <button type="submit" className="dash-btn" disabled={busy || !answer.trim()}>
            {busy ? "Sending…" : "Send and return to review"}
          </button>
        </form>
      )}
      {!state.record && !state.error && <p role="status">Loading review record…</p>}
      {state.record && <ReviewRecord record={state.record} />}
    </section>
  );
}

export function DecisionAnalysis({ run }) {
  return (
    <div className="dash di">
      <Explanation run={run} />
      <Trace run={run} />
      <Confidence run={run} />
      <Evidence run={run} />
    </div>
  );
}

export default function DecisionView({ run, runs = [], token, onChanged }) {
  const status = run.status || "published";
  const meta = statusMeta(status);
  const approved = isPublished(run);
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
        {!approved && <p className="di-decision"><strong>{withheldNotice(status).title}.</strong> {withheldNotice(status).message}</p>}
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
              {ACTIONS[run.review_action] || UNREVIEWED_ACTION[status] || meta.label}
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

      {token && run.id && <ReviewThread key={run.id} run={run} token={token} onChanged={onChanged} />}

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
      {token && <History key={run.run_id} run={run} runs={runs} token={token} />}
    </div>
  );
}
