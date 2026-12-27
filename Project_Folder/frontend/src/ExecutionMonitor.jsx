import { useEffect, useRef, useState } from "react";
import { apiRequest, followProgress } from "./api";
import LoadError from "./LoadError";
import { AGENT_STEPS, normalizeAgentStatus } from "./WorkspaceVisuals";
import WorkflowGraph from "./WorkflowGraph";
import "./ExecutionMonitor.css";

// Used only for runs saved before dependency data was recorded.
const FALLBACK_GRAPH = AGENT_STEPS.map((step, i) => ({
  id: step.id,
  agent_id: step.id,
  kind: "agent",
  when: "",
  label: step.id === "response" ? "Response Generation" : step.short,
  depends_on: AGENT_STEPS.slice(0, i).map((s) => s.id),
}));
const EXTRA_STATUS = { skipped: "Skipped", waiting: "Awaiting admin" };
const statusView = (status, live) =>
  EXTRA_STATUS[status]
    ? { label: EXTRA_STATUS[status], tone: status }
    : status === "pending" && !live
      ? { label: "Not run", tone: "pending" }
      : normalizeAgentStatus(status);

const RUN_EVENTS = {
  run_started: "Run started",
  run_completed: "Run completed",
  run_failed: "Run failed",
  run_interrupted: "Run interrupted",
  review_published: "Published by an administrator",
  review_approved: "Approved, waiting for publication",
  review_rejected: "Rejected by an administrator",
  review_clarification_requested: "Clarification requested",
  clarification_received: "Clarification received",
  review_reopened: "Returned to review",
};

// State as it was after the first `count` stored events. Nothing is invented:
// every value comes from an event the backend recorded.
export function replayTrace(trace, count) {
  const agents = new Map();
  let conditions = {};
  const events = trace.events.slice(0, count);
  for (const event of events) {
    const entry = agents.get(event.node);
    if (event.type === "run_started") {
      agents.clear();
      conditions = {};
    } else if (event.type === "started") {
      agents.set(event.node, { id: event.node, status: "running", started_at: event.at, finished_at: null, retries: [] });
    } else if (event.type === "retry" && entry) {
      entry.retries = [...entry.retries, { reason: event.detail, at: event.at }];
    } else if (["completed", "failed", "timed_out"].includes(event.type) && entry) {
      entry.status = event.type === "completed" ? "completed" : "error";
      entry.finished_at = event.at;
      entry.error = event.type === "completed" ? null : event.detail;
      entry.timed_out = event.type === "timed_out";
    } else if (event.type.startsWith("branch_")) {
      conditions[event.node] = { met: event.type === "branch_taken", reason: event.detail };
    }
  }
  const core = new Set((trace.graph || FALLBACK_GRAPH).filter((n) => n.kind === "agent").map((n) => n.id));
  const all = [...agents.values()];
  return {
    ...trace,
    status: undefined,
    agents: all.filter((a) => core.has(a.id)),
    tasks: all.filter((a) => !core.has(a.id)),
    conditions,
    events,
  };
}

function describe(event, nameOf) {
  if (RUN_EVENTS[event.type]) {
    return event.detail ? `${RUN_EVENTS[event.type]}: ${event.detail}` : RUN_EVENTS[event.type];
  }
  const node = nameOf(event.node);
  if (event.type === "started") {
    return event.from.length
      ? `Handoff: ${event.from.map(nameOf).join(" + ")} to ${node}`
      : `${node} started`;
  }
  if (event.type === "completed") return `${node} completed`;
  if (event.type === "failed") return `${node} failed: ${event.detail}`;
  if (event.type === "timed_out") return `${node} timed out: ${event.detail}`;
  if (event.type === "retry") return `${node} retried: ${event.detail}`;
  const taken = event.type === "branch_taken" ? "taken" : "not taken";
  return `${node} path ${taken}: ${event.detail}`;
}
const clock = (ms) => new Date(ms).toLocaleTimeString();
const span = (ms) => (ms < 60000 ? `${(ms / 1000).toFixed(1)}s` : `${Math.floor(ms / 60000)}m ${Math.round((ms % 60000) / 1000)}s`);

export default function ExecutionMonitor({ token, requestId, live, result }) {
  const [received, setReceived] = useState(null);
  const [streamError, setStreamError] = useState("");
  const [now, setNow] = useState(() => Date.now());
  const [step, setStep] = useState(null); // replay position; null shows the latest state
  const [playing, setPlaying] = useState(false);
  const liveRef = useRef(live);
  const statusRef = useRef(null);
  const lookup = requestId || result?.run_id;

  // A submitted request is followed as it happens; a saved run is read once.
  // Following continues while the server says it is running, even if the
  // submitting request was lost.
  useEffect(() => {
    liveRef.current = live;
    if (!lookup) return undefined;
    let stopped = false;
    const receive = (data) => {
      if (stopped) return;
      statusRef.current = data.status;
      setReceived({ data, at: Date.now() });
      setNow(Date.now());
    };
    const fail = (message) => !stopped && setStreamError(message);
    let stop = () => {};
    if (requestId) {
      stop = followProgress(requestId, token, {
        onData: receive,
        onError: fail,
        keepGoing: () => liveRef.current || statusRef.current === "running",
      });
    } else {
      apiRequest(`/api/scenarios/progress/${encodeURIComponent(lookup)}`, token)
        .then(receive)
        .catch((error) => fail(error.message));
    }
    return () => {
      stopped = true;
      stop();
    };
  }, [lookup, requestId, live, token]);

  const progress = received?.data;
  const saved_trace = result?.workflow?.graph ? result.workflow : null;
  const useStored =
    progress?.graph && (live || !saved_trace || progress.events.length >= saved_trace.events.length);
  const latest = useStored ? progress : saved_trace;
  const running = live || (useStored && progress.status === "running");
  const history = latest?.events || [];
  const replaying = step !== null && !running && history.length > 0;
  const trace = replaying ? replayTrace(latest, step) : latest;

  // Running durations keep counting between updates.
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [running]);

  useEffect(() => {
    if (!playing) return undefined;
    const timer = setTimeout(() => {
      if (step >= history.length) setPlaying(false);
      else setStep(step + 1);
    }, 800);
    return () => clearTimeout(timer);
  }, [playing, step, history.length]);

  const stored = latest?.outputs || {};
  const outputs = replaying ? {} : { ...(result?.workflow?.outputs || {}), ...stored };
  const graph = trace?.graph || FALLBACK_GRAPH;
  const serverTime = replaying
    ? Date.parse(trace.events.at(-1)?.at)
    : progress ? Date.parse(progress.server_time) + Math.max(0, now - received.at) : null;

  // Status of a routing node comes from the recorded condition and the review state.
  const routeStatus = (id) => {
    const condition = trace?.conditions?.[id];
    const needsReview = trace?.conditions?.human_review?.met ?? (!replaying && result?.status && result.status !== "published" || undefined);
    const published = replaying
      // The latest review change decides: a publication can be withdrawn.
      ? trace.events.findLast((e) => e.type.startsWith("review_"))?.type === "review_published"
      : result ? !result.status || result.status === "published" : trace?.review_status === "published";
    const reviewStatus = replaying ? undefined : result?.status || trace?.review_status;
    // Approval and rejection both finish the human review; only publishing releases.
    const decided = published || reviewStatus === "approved" || reviewStatus === "rejected";
    if (id === "human_review" && needsReview) return decided ? "completed" : "waiting";
    if (id === "publish" && needsReview) {
      return published ? "completed" : reviewStatus === "rejected" ? "skipped" : "pending";
    }
    if (!condition) return "pending";
    return condition.met ? "completed" : "skipped";
  };

  const nodes = graph.map((node) => {
    const tracked = [...(trace?.agents || []), ...(trace?.tasks || [])].find((a) => a.id === node.id);
    const core = node.kind === "agent";
    // A replay shows only what was known at that point, never the final result.
    const output = core && !replaying ? result?.agents?.find((a) => a.id === node.id) : null;
    const saved = core && !replaying ? result?.agent_statuses?.find((a) => a.id === node.id) : null;
    const condition = trace?.conditions?.[node.id];
    const status = node.kind === "route"
      ? routeStatus(node.id)
      : tracked?.status || saved?.status || output?.status || (condition && !condition.met ? "skipped" : "pending");
    const start = tracked ? Date.parse(tracked.started_at) : null;
    const end = tracked?.finished_at ? Date.parse(tracked.finished_at) : null;
    const until = end ?? (start && (running || replaying) ? serverTime : null);
    return {
      id: node.id,
      agentId: node.agent_id,
      kind: node.kind,
      when: node.when,
      dependsOn: node.depends_on,
      condition,
      name: node.label,
      status,
      ...statusView(status, running || replaying),
      ...(tracked?.timed_out ? { label: "Timed out" } : {}),
      start,
      end,
      duration: start && until ? Math.max(0, until - start) : null,
      error: tracked?.error || output?.error || saved?.message,
      retries: tracked?.retries || [],
      output: replaying
        ? (status === "completed" && stored[node.id]) || ""
        : core
          ? (output?.status === "completed" ? output.analysis : status === "completed" && stored[node.id]) || ""
          : outputs[node.id] || "",
    };
  });
  // The list shows the five agents, plus follow-up tasks that actually ran.
  const rows = nodes.filter((n) => n.kind === "agent" || (n.kind === "follow_up" && n.start));
  const nameOf = (id) => nodes.find((n) => n.id === id)?.name || id;
  const events = trace?.events || [];

  const timed = rows.filter((r) => r.duration !== null);
  const origin = Math.min(...timed.map((r) => r.start));
  const total = Math.max(1, ...timed.map((r) => r.start - origin + r.duration));
  const agentRows = rows.filter((r) => r.kind === "agent");
  const done = agentRows.filter((r) => r.status === "completed").length;

  if (!running && !history.length && !timed.length && !result?.agents?.length && !result?.agent_statuses?.length) return null;

  return (
    <section className="xm" aria-label="Agent execution monitor">
      <header className="xm-head">
        <h3>Agent execution</h3>
        <span aria-live="polite">{done} of {agentRows.length} agents completed</span>
      </header>
      {streamError && <p className="xm-error" role="alert">Live updates interrupted: {streamError}</p>}
      {!replaying && (progress?.status === "failed" || progress?.status === "interrupted") && useStored && (
        <p className="xm-error" role="status">{describe(history.at(-1), nameOf)}</p>
      )}
      {!running && history.length > 0 && (
        <div className="xm-replay">
          {replaying ? (
            <>
              <button
                type="button"
                onClick={() => {
                  if (!playing && step >= history.length) setStep(1);
                  setPlaying(!playing);
                }}
              >
                {playing ? "Pause" : "Play"}
              </button>
              <input
                type="range"
                min="1"
                max={history.length}
                value={step}
                aria-label="Replay position"
                onChange={(event) => {
                  setPlaying(false);
                  setStep(Number(event.target.value));
                }}
              />
              <button type="button" onClick={() => { setPlaying(false); setStep(null); }}>Exit replay</button>
              <small aria-live="polite">
                Replaying stored event {step} of {history.length}: {describe(history[step - 1], nameOf)}
              </small>
            </>
          ) : (
            <button type="button" onClick={() => { setStep(1); setPlaying(true); }}>Replay execution</button>
          )}
        </div>
      )}
      <WorkflowGraph
        nodes={nodes}
        result={replaying ? undefined : result}
        live={running || replaying}
        held={Boolean(latest?.withheld) && !result?.agents?.length}
        clock={clock}
        span={span}
        outputs={outputs}
      />
      <ol className="xm-list">
        {rows.map((r) => (
          <li key={r.id} className={`xm-row xm-row--${r.tone}`} aria-current={r.status === "running" ? "step" : undefined}>
            <div className="xm-line">
              <strong>{r.name}</strong>
              <span className="xm-status">{r.label}</span>
              <span className="xm-time">{r.duration !== null ? span(r.duration) : ""}</span>
            </div>
            <div className="xm-track" aria-hidden="true">
              {r.duration !== null && (
                <span style={{ left: `${((r.start - origin) / total) * 100}%`, width: `${(r.duration / total) * 100}%` }} />
              )}
            </div>
            <small>
              {r.start
                ? `Started ${clock(r.start)}${r.end ? `, finished ${clock(r.end)}` : ""}`
                : r.status === "pending" ? "Not started" : "Timing not recorded for this run"}
            </small>
            {r.retries.map((item) => (
              <small key={item.at} className="xm-retry">Retry at {clock(Date.parse(item.at))}: {item.reason}</small>
            ))}
            {r.error && <p className="xm-error">{r.error}</p>}
            {r.output && (
              <details>
                <summary>View output</summary>
                <pre>{r.output}</pre>
              </details>
            )}
          </li>
        ))}
      </ol>
      {events.length > 0 && (
        <details className="xm-history">
          <summary>Handoffs and execution history ({events.length})</summary>
          <ol>
            {events.map((event, i) => (
              <li key={i}>
                <time dateTime={event.at}>{clock(Date.parse(event.at))}</time> {describe(event, nameOf)}
              </li>
            ))}
          </ol>
        </details>
      )}
    </section>
  );
}

// Every execution, including failed and interrupted ones that produced no run.
export function ExecutionHistory({ token }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [picked, setPicked] = useState(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let stopped = false;
    apiRequest("/api/scenarios/executions?limit=20", token)
      .then((data) => {
        if (stopped) return;
        setRows(data);
        setError("");
      })
      .catch((loadError) => !stopped && setError(loadError.message));
    return () => {
      stopped = true;
    };
  }, [token, version]);

  return (
    <section className="xm xm-past" aria-label="Execution history">
      <header className="xm-head">
        <h3>Execution history</h3>
        <button type="button" onClick={() => setVersion(version + 1)}>Refresh</button>
      </header>
      {error && (
        <LoadError message={`Could not load executions: ${error}`} onRetry={() => setVersion(version + 1)} />
      )}
      {!rows && !error && <p role="status">Loading executions…</p>}
      {rows?.length === 0 && <p>No executions recorded yet.</p>}
      <ul className="xm-list">
        {rows?.map((row) => (
          <li key={row.request_id}>
            <button
              type="button"
              className="xm-past-row"
              aria-expanded={picked === row.request_id}
              onClick={() => setPicked(picked === row.request_id ? null : row.request_id)}
            >
              <strong>{row.status}</strong>
              <time dateTime={row.started_at}>{new Date(row.started_at).toLocaleString()}</time>
              <span>{row.scenario}</span>
            </button>
            {picked === row.request_id && <ExecutionMonitor token={token} requestId={row.request_id} />}
          </li>
        ))}
      </ul>
    </section>
  );
}
