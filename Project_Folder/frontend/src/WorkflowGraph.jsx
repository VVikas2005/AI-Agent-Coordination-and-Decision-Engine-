import { useLayoutEffect, useRef, useState } from "react";
import { Icon, AGENT_STEPS } from "./WorkspaceVisuals";
import "./WorkflowGraph.css";

const ROUTE_ICONS = { human_review: "alert", publish: "send" };
const iconFor = (node) =>
  ROUTE_ICONS[node.id] || AGENT_STEPS.find((step) => step.id === node.agentId)?.icon || "network";
// Captions for columns that hold a pair of branches, chosen by the recorded node kind.
const GROUP_LABELS = { follow_up: "Parallel branches", route: "Review and publish" };

// Column for each node: one after the furthest thing it depends on.
function levelsOf(nodes) {
  const level = {};
  nodes.forEach((n) => {
    level[n.id] = Math.max(-1, ...n.dependsOn.map((d) => level[d] ?? -1)) + 1;
  });
  return nodes.reduce((columns, n) => {
    (columns[level[n.id]] ||= []).push(n);
    return columns;
  }, []);
}

// Arrows to draw: each dependency unless a step that actually ran already carries it.
// The other dependencies are still marked "Feeds selected".
function edgesOf(nodes) {
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const reaches = (from, to) =>
    byId[from]?.dependsOn.some((d) => d === to || (byId[d]?.tone !== "skipped" && reaches(d, to)));
  return nodes.flatMap((n) =>
    n.dependsOn
      .filter((d) => byId[d])
      .filter((d) => !n.dependsOn.some((o) => o !== d && byId[o]?.tone !== "skipped" && reaches(o, d)))
      .map((d) => ({ from: d, to: n.id })),
  );
}

export default function WorkflowGraph({ nodes, result, live, held, clock, span, outputs }) {
  const [picked, setPicked] = useState(null);
  const [lines, setLines] = useState([]);
  const flow = useRef(null);
  const auto =
    nodes.find((n) => n.tone === "failed") || nodes.find((n) => n.tone === "running") || nodes[0];
  const agent = nodes.find((n) => n.id === picked) || auto;
  const edges = edgesOf(nodes);
  // Anything that can move or resize a card redraws the connectors.
  const signature = [agent.id, ...nodes.map((n) => `${n.id}:${n.tone}:${n.label}:${n.duration !== null}:${n.retries.length}`)].join("|");

  // Connectors are measured from the rendered nodes, so they follow either layout.
  useLayoutEffect(() => {
    const box = flow.current;
    if (!box) return undefined;
    const draw = () => {
      const origin = box.getBoundingClientRect();
      const rect = (id) => box.querySelector(`[data-node="${id}"]`)?.getBoundingClientRect();
      const across = getComputedStyle(box).flexDirection === "row";
      setLines(
        edges.map(({ from, to }) => {
          const a = rect(from);
          const b = rect(to);
          if (!a || !b) return null;
          const [x1, y1, x2, y2] = across
            ? [a.right, a.top + a.height / 2, b.left, b.top + b.height / 2]
            : [a.left + a.width / 2, a.bottom, b.left + b.width / 2, b.top];
          const [sx, sy, ex, ey] = [x1 - origin.left, y1 - origin.top, x2 - origin.left, y2 - origin.top];
          const d = across
            ? `M${sx},${sy} C${(sx + ex) / 2},${sy} ${(sx + ex) / 2},${ey} ${ex},${ey}`
            : `M${sx},${sy} C${sx},${(sy + ey) / 2} ${ex},${(sy + ey) / 2} ${ex},${ey}`;
          return { key: `${from}-${to}`, from, to, d };
        }).filter(Boolean),
      );
    };
    draw();
    const watcher = new ResizeObserver(draw);
    watcher.observe(box);
    return () => watcher.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature]);

  const tones = Object.fromEntries(nodes.map((n) => [n.id, n.tone]));
  const inputs = nodes.filter((n) => agent.dependsOn.includes(n.id) && n.kind !== "route" && n.tone !== "skipped");

  const withheld = result && (result.review_action === "manual" || (result.status && result.status !== "published"));
  const missing = (n) => {
    if (withheld) return "Withheld by the review process.";
    if (n.tone === "failed") return "This step failed without producing an output.";
    if (n.tone === "skipped") return "This branch was not needed, so nothing was run.";
    if (held && n.tone === "completed") return "Stored. Shown only if the run passes the review rules.";
    if (live) return n.tone === "completed" ? "Available when the whole run returns." : "Not produced yet.";
    return "No output was returned for this step.";
  };
  const issues = agent.id === "response" ? (result?.validation || []).filter((v) => v.agent !== "response") : [];
  const memory = agent.kind !== "route" && agent.id !== "response" ? result?.memory_used || [] : [];

  const block = (title, text, key) => (
    <details key={key}>
      <summary>{title}</summary>
      <pre>{text}</pre>
    </details>
  );

  return (
    <div className="wg">
      <div className="wg-canvas">
        <ol className="wg-flow" ref={flow} aria-label="Workflow graph, in dependency order">
          <li className="wg-edges" aria-hidden="true">
            <svg>
              {lines.map((line) => (
                <path
                  key={line.key}
                  d={line.d}
                  className={`wg-edge wg--${tones[line.from] === "skipped" ? "skipped" : tones[line.to]}`}
                />
              ))}
            </svg>
          </li>
          {levelsOf(nodes).map((column) => {
            const group = column.length > 1 ? GROUP_LABELS[column[0].kind] : undefined;
            return (
              <li key={column[0].id} className={`wg-column${group ? " wg-column--group" : ""}`}>
                {group && <span className="wg-group" aria-hidden="true">{group}</span>}
                <ul aria-label={column.length > 1 ? "Parallel or alternative branches" : undefined}>
                  {column.map((n) => (
                    <li key={n.id} className={`wg-step wg--${n.tone}`}>
                      <button
                        type="button"
                        data-node={n.id}
                        className={`wg-node${n.when ? " wg-node--conditional" : ""}${agent.dependsOn.includes(n.id) ? " is-source" : ""}`}
                        aria-pressed={n.id === agent.id}
                        aria-current={n.tone === "running" ? "step" : undefined}
                        aria-controls="wg-detail"
                        onClick={() => setPicked(n.id)}
                      >
                        <span className="wg-icon"><Icon name={iconFor(n)} size={16} /></span>
                        <strong>{n.name}</strong>
                        <span className="wg-state">{n.label}</span>
                        {(n.duration !== null || n.retries.length > 0) && (
                          <span className="wg-meta">
                            {n.duration !== null && <small>{span(n.duration)}</small>}
                            {n.retries.length > 0 && <small className="wg-retries">Retries: {n.retries.length}</small>}
                          </span>
                        )}
                        {agent.dependsOn.includes(n.id) && n.tone !== "skipped" && <small className="wg-feeds">Feeds selected</small>}
                      </button>
                    </li>
                  ))}
                </ul>
              </li>
            );
          })}
        </ol>
      </div>

      <div className="wg-detail" id="wg-detail" role="region" aria-label={`${agent.name} details`}>
        <h4>{agent.name}: {agent.label}</h4>
        {agent.when && (
          <p>
            Runs when: {agent.when}.
            {agent.condition ? ` This run: ${agent.condition.reason}.` : " Not evaluated yet."}
          </p>
        )}
        {agent.kind !== "route" && (
          <>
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
            {inputs.map((n) =>
              n.output ? block(`${n.name} output`, n.output, n.id) : <p key={n.id}>{n.name} output: {missing(n)}</p>,
            )}
            {issues.length > 0 &&
              block("Validation findings", issues.map((v) => `${v.agent}, ${v.field}: ${v.issue}`).join("\n"), "issues")}

            <h5>Output</h5>
            {agent.id === "research" && outputs.research_initial &&
              block("Output before follow-up tasks", outputs.research_initial, "initial")}
            {agent.output ? <pre key={agent.id}>{agent.output}</pre> : <p>{missing(agent)}</p>}
          </>
        )}
      </div>
    </div>
  );
}
