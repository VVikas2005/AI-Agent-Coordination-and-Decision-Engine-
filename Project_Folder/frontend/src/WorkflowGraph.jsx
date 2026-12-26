import { useState } from "react";
import { Icon, AGENT_STEPS } from "./WorkspaceVisuals";
import "./WorkflowGraph.css";

// The backend runs agents in AGENT_STEPS order; each receives the scenario and every earlier agent's output.
export default function WorkflowGraph({ rows, result, live, clock, span }) {
  const [picked, setPicked] = useState(null);
  const auto =
    rows.findIndex((r) => r.tone === "failed") + 1 ||
    rows.findIndex((r) => r.tone === "running") + 1 ||
    1;
  const index = picked ?? auto - 1;
  const agent = rows[index];
  const upstream = rows.slice(0, index);

  const withheld = result && (result.review_action === "manual" || (result.status && result.status !== "approved"));
  const missing = (r) => {
    if (withheld) return "Withheld by the review process.";
    if (r.tone === "failed") return "This agent failed without producing an output.";
    if (live) return r.tone === "completed" ? "Available when the whole run returns." : "Not produced yet.";
    return "No output was returned for this agent.";
  };
  const issues = agent.id === "response" ? (result?.validation || []).filter((v) => v.agent !== "response") : [];
  const memory = agent.id !== "response" ? result?.memory_used || [] : [];

  const block = (title, text, key) => (
    <details key={key}>
      <summary>{title}</summary>
      <pre>{text}</pre>
    </details>
  );

  return (
    <div className="wg">
      <ol className="wg-flow" aria-label="Workflow graph, in execution order">
        {rows.map((r, i) => (
          <li key={r.id} className={`wg-step wg--${r.tone}`}>
            <button
              type="button"
              className={`wg-node${i < index ? " is-source" : ""}`}
              aria-pressed={i === index}
              aria-controls="wg-detail"
              onClick={() => setPicked(i)}
            >
              <Icon name={AGENT_STEPS[i].icon} size={18} />
              <strong>{r.name}</strong>
              <span className="wg-state">{r.label}</span>
              {r.duration !== null && <small>{span(r.duration)}</small>}
              {i < index && <small className="wg-feeds">Feeds selected</small>}
            </button>
          </li>
        ))}
      </ol>

      <div className="wg-detail" id="wg-detail" role="region" aria-label={`${agent.name} details`}>
        <h4>{agent.name}: {agent.label}</h4>
        <dl>
          <dt>Started</dt><dd>{agent.start ? clock(agent.start) : "Not recorded"}</dd>
          <dt>Finished</dt><dd>{agent.end ? clock(agent.end) : "Not recorded"}</dd>
          <dt>Duration</dt><dd>{agent.duration !== null ? span(agent.duration) : "Not recorded"}</dd>
          <dt>Retries</dt><dd>{agent.retries.length ? agent.retries.map((x) => x.reason).join("; ") : "None recorded"}</dd>
        </dl>
        {agent.error && <p className="xm-error">{agent.error}</p>}

        <h5>Inputs</h5>
        {result?.scenario ? block("Scenario", result.scenario, "scenario") : <p>Scenario: the text you submitted.</p>}
        {memory.length > 0 && <p>Past runs used as memory: {memory.join(", ")}</p>}
        {upstream.map((r) =>
          r.output ? block(`${r.name} output`, r.output, r.id) : <p key={r.id}>{r.name} output: {missing(r)}</p>,
        )}
        {issues.length > 0 &&
          block("Validation findings", issues.map((v) => `${v.agent}, ${v.field}: ${v.issue}`).join("\n"), "issues")}

        <h5>Output</h5>
        {agent.output ? <pre key={agent.id}>{agent.output}</pre> : <p>{missing(agent)}</p>}
      </div>
    </div>
  );
}
