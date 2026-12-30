import { useId, useState } from "react";
import { motion, useReducedMotion } from "framer-motion";

const ICONS = {
  grid: (
    <>
      <rect x="3.5" y="3.5" width="7" height="7" rx="1.5" />
      <rect x="13.5" y="3.5" width="7" height="7" rx="1.5" />
      <rect x="3.5" y="13.5" width="7" height="7" rx="1.5" />
      <rect x="13.5" y="13.5" width="7" height="7" rx="1.5" />
    </>
  ),
  network: (
    <>
      <circle cx="12" cy="12" r="2.6" />
      <circle cx="5" cy="5.5" r="1.8" />
      <circle cx="19" cy="5.5" r="1.8" />
      <circle cx="5" cy="18.5" r="1.8" />
      <circle cx="19" cy="18.5" r="1.8" />
      <path d="M6.4 6.9 10 10.2M17.6 6.9 14 10.2M6.4 17.1 10 13.8M17.6 17.1 14 13.8" />
    </>
  ),
  history: (
    <>
      <path d="M3.5 11a8.5 8.5 0 1 1 2.3 5.8" />
      <path d="M3.5 5.5V11H9" />
      <path d="M12 7.5V12l3 1.8" />
    </>
  ),
  shield: (
    <>
      <path d="M12 3 4.5 6v5.5c0 4.7 3.1 8.2 7.5 9.5 4.4-1.3 7.5-4.8 7.5-9.5V6L12 3Z" />
      <path d="m8.8 12 2.2 2.2 4.3-4.5" />
    </>
  ),
  text: (
    <>
      <path d="M4 6h11M4 10h16M4 14h13M4 18h8" />
      <path d="m16.5 14.5 3 3M19.5 14.5l-3 3" />
    </>
  ),
  truck: (
    <>
      <path d="M3 6.5h10.5v9H3zM13.5 9.5h4l3 3v3h-7z" />
      <circle cx="7" cy="17.5" r="1.8" />
      <circle cx="17" cy="17.5" r="1.8" />
    </>
  ),
  chart: (
    <>
      <path d="M4 19.5h16M6.5 16v-5M11 16V7M15.5 16v-7.5M20 16V4.5" />
      <path d="m14.2 5.2 1.3-1.2 4.5 0" />
    </>
  ),
  alert: (
    <>
      <path d="M12 3.5 3.5 18.5h17L12 3.5Z" />
      <path d="M12 9.5v4.2M12 16.3h.01" />
    </>
  ),
  users: (
    <>
      <circle cx="9" cy="8.5" r="3" />
      <path d="M3.5 19c.5-3.2 2.7-5 5.5-5s5 1.8 5.5 5" />
      <path d="M16 6.2a2.8 2.8 0 0 1 0 5.4M17 14.4c2.1.4 3.3 2 3.5 4.6" />
    </>
  ),
  rocket: (
    <>
      <path d="M13.5 4.5c3.2-1 6-0.8 6-0.8s.2 2.8-.8 6c-1.2 3.6-4.7 6.4-7.7 7.4l-4.6-4.6c1-3 3.8-6.5 7.1-8Z" />
      <circle cx="15" cy="9" r="1.3" />
      <path d="m7.4 13-3.4.8 1.8 1.8M11 16.7l-.8 3.4-1.8-1.8" />
    </>
  ),
  chat: (
    <>
      <path d="M20 11.5a7 7 0 0 1-7 7H8l-4 2.5 1.2-4.2A7 7 0 1 1 20 11.5Z" />
      <path d="M9 11.5h.01M12.5 11.5h.01M16 11.5h.01" />
    </>
  ),
  sparkle: (
    <>
      <path d="m12 3 1.7 5.3L19 10l-5.3 1.7L12 17l-1.7-5.3L5 10l5.3-1.7L12 3Z" />
      <path d="m18.5 16.5.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7.7-2Z" />
    </>
  ),
  arrow: <path d="M5 12h14m-5.5-5.5L19 12l-5.5 5.5" />,
  compass: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="m15.5 8.5-2.2 5-5 2.2 2.2-5 5-2.2Z" />
    </>
  ),
  search: (
    <>
      <circle cx="10.8" cy="10.8" r="6.3" />
      <path d="m15.5 15.5 4.5 4.5" />
    </>
  ),
  bars: (
    <>
      <path d="M4.5 19.5h15" />
      <rect x="6" y="12" width="3" height="6" rx="0.8" />
      <rect x="10.5" y="8" width="3" height="10" rx="0.8" />
      <rect x="15" y="5" width="3" height="13" rx="0.8" />
    </>
  ),
  scale: (
    <>
      <path d="M12 4v15M8 19h8M5 8h14M6 8l-2.5 5a3 3 0 0 0 5 0L6 8ZM18 8l-2.5 5a3 3 0 0 0 5 0L18 8Z" />
    </>
  ),
  send: (
    <>
      <path d="M20 4 3.5 10.5l6.2 2.3 2.3 6.2L20 4Z" />
      <path d="M9.7 12.8 20 4" />
    </>
  ),
  check: <path d="m5 12.5 4.5 4.5L19 7" />,
  layers: (
    <>
      <path d="m12 3 9 5-9 5-9-5 9-5Z" />
      <path d="m3 13 9 5 9-5M3 17.5l9 5 9-5" />
    </>
  ),
  lock: (
    <>
      <rect x="5" y="10.5" width="14" height="10" rx="2" />
      <path d="M8.5 10.5V7.5a3.5 3.5 0 0 1 7 0v3" />
    </>
  ),
  home: (
    <>
      <path d="M3 10.5 12 3l9 7.5" />
      <path d="M5.5 9.8V21h13V9.8" />
    </>
  ),
  report: (
    <>
      <path d="M7 3.5h7l4 4V20.5H7z" />
      <path d="M14 3.5v4h4M9.5 12h5M9.5 16h5" />
    </>
  ),
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
  chevronLeft: <path d="m14.5 6-6 6 6 6" />,
  chevronRight: <path d="m9.5 6 6 6-6 6" />,
  sun: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2.5v2.5M12 19v2.5M4.2 4.2l1.8 1.8M18 18l1.8 1.8M2.5 12H5M19 12h2.5M4.2 19.8 6 18M18 6l1.8-1.8" />
    </>
  ),
  moon: <path d="M14.5 3.5a8.5 8.5 0 1 0 6 14.5 7 7 0 1 1-6-14.5Z" />,
  bell: (
    <>
      <path d="M12 4a4 4 0 0 0-4 4v3l-1.5 2.5h11L16 11V8a4 4 0 0 0-4-4Z" />
      <path d="M9.5 18a2.7 2.7 0 0 0 5 0" />
    </>
  ),
};

export function Icon({ name, size = 16, className = "" }) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {ICONS[name] || ICONS.grid}
    </svg>
  );
}

export const NAV_ICONS = {
  workspace: "grid",
  agents: "network",
  history: "history",
  quality: "shield",
};

export const AGENT_STEPS = [
  {
    id: "planning",
    step: "01",
    label: "Planning Agent",
    short: "Planning",
    icon: "compass",
    focus: "Scope and constraints",
    detail: "Frames the decision objective, extracts explicit facts and constraints, and sets evaluation criteria.",
    outputs: "Objective · Constraints · Criteria",
  },
  {
    id: "research",
    step: "02",
    label: "Research Agent",
    short: "Research",
    icon: "search",
    focus: "Evidence and unknowns",
    detail: "Separates confirmed facts from assumptions and flags missing information to verify before acting.",
    outputs: "Evidence · Unknowns · Verification",
  },
  {
    id: "analysis",
    step: "03",
    label: "Analysis Agent",
    short: "Analysis",
    icon: "bars",
    focus: "Options and trade-offs",
    detail: "Compares realistic alternatives, builds the weighted decision matrix, and assesses material risks.",
    outputs: "Options · Matrix · Risks",
  },
  {
    id: "decision",
    step: "04",
    label: "Decision Agent",
    short: "Decision",
    icon: "scale",
    focus: "Recommendation",
    detail: "Selects the safest justified path, defines triggers, and flags runs requiring human governance review.",
    outputs: "Decision · Triggers · Governance",
  },
  {
    id: "response",
    step: "05",
    label: "Response Agent",
    short: "Response",
    icon: "send",
    focus: "Decision brief",
    detail: "Synthesizes upstream agent findings into a clear, actionable executive decision brief.",
    outputs: "Brief · Actions · Reassess rules",
  },
];

const STATUS_LABELS = {
  pending: "Pending",
  running: "Running",
  completed: "Completed",
  error: "Failed",
};

export function normalizeAgentStatus(raw) {
  const key = String(raw || "pending").toLowerCase();
  return {
    label: STATUS_LABELS[key] || "Pending",
    tone: key === "completed" ? "completed" : key === "running" ? "running" : key === "error" ? "failed" : "pending",
  };
}

export function cleanInlineText(text) {
  return String(text || "")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/__(.+?)__/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** Central decision-engine medallion — custom SVG, no imagery. */
export function DecisionEngineCore({
  isActive = false,
  size = 96,
  showCaption = false,
}) {
  const reduced = useReducedMotion();
  const uid = useId().replace(/:/g, "");
  const glowId = `wsCoreGlow-${uid}`;
  const gemId = `wsGemGrad-${uid}`;
  const spokes = [
    { x: 60, y: 15, label: "01" },
    { x: 101, y: 45, label: "02" },
    { x: 85, y: 95, label: "03" },
    { x: 35, y: 95, label: "04" },
    { x: 19, y: 45, label: "05" },
  ];

  return (
    <div
      className={`ws-core${isActive ? " is-live" : ""}`}
      style={{ "--ws-core-size": `${size}px` }}
      aria-hidden="true"
    >
      <div className="ws-core-frame">
        <svg viewBox="0 0 120 120" className="ws-core-svg">
          <defs>
            <radialGradient id={glowId} cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#7C88F0" stopOpacity={isActive ? "0.28" : "0.14"} />
              <stop offset="62%" stopColor="#8B96F2" stopOpacity="0.06" />
              <stop offset="100%" stopColor="#1A2232" stopOpacity="0" />
            </radialGradient>
            <linearGradient id={gemId} x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#EEF0FF" />
              <stop offset="55%" stopColor="#7C88F0" />
              <stop offset="100%" stopColor="#D7B16D" />
            </linearGradient>
          </defs>
          <circle cx="60" cy="60" r="56" fill={`url(#${glowId})`} />
          <motion.circle
            className="ws-core-orbit"
            cx="60"
            cy="60"
            r="52"
            strokeDasharray="2 7"
            animate={reduced ? undefined : { rotate: 360 }}
            transition={{ duration: isActive ? 22 : 48, repeat: Infinity, ease: "linear" }}
            style={{ transformOrigin: "60px 60px" }}
          />
          <motion.circle
            className="ws-core-orbit-arc"
            cx="60"
            cy="60"
            r="44"
            strokeDasharray="48 228"
            animate={reduced ? undefined : { rotate: -360 }}
            transition={{ duration: isActive ? 14 : 34, repeat: Infinity, ease: "linear" }}
            style={{ transformOrigin: "60px 60px" }}
          />
          <circle className="ws-core-ring" cx="60" cy="60" r="44" />
          <polygon
            className="ws-core-pentagon"
            points="60,15 101,45 85,95 35,95 19,45"
          />
          {spokes.map((spoke, index) => (
            <g key={spoke.label}>
              <line className="ws-core-spoke" x1="60" y1="60" x2={spoke.x} y2={spoke.y} />
              <motion.circle
                className={`ws-core-node${index === 3 ? " is-decision" : ""}`}
                cx={spoke.x}
                cy={spoke.y}
                r="3.2"
                animate={
                  isActive && !reduced
                    ? { opacity: [0.45, 1, 0.45], scale: [1, 1.35, 1] }
                    : undefined
                }
                transition={{
                  duration: 2,
                  delay: index * 0.28,
                  repeat: Infinity,
                  ease: "easeInOut",
                }}
                style={{ transformOrigin: `${spoke.x}px ${spoke.y}px` }}
              />
            </g>
          ))}
          <circle className="ws-core-halo" cx="60" cy="60" r="24" />
          <path
            className="ws-core-gem"
            d="M60 44 74 60 60 76 46 60 60 44Z"
            stroke={`url(#${gemId})`}
          />
          <path
            className="ws-core-gem-inner"
            d="M60 52 67 60 60 68 53 60 60 52Z"
          />
          <circle className="ws-core-center-dot" cx="60" cy="60" r="2" />
        </svg>
      </div>
      {showCaption ? <span className="ws-core-caption">CogniDecision</span> : null}
    </div>
  );
}

/** Five connected workflow stages with honest, backend-driven statuses. */
export function AgentPipeline({ statuses, isAnalyzing = false, variant = "showcase" }) {
  const reduced = useReducedMotion();
  const [focusedId, setFocusedId] = useState(null);
  const hasStatuses = Array.isArray(statuses) && statuses.length > 0;
  const byId = new Map(hasStatuses ? statuses.map((item) => [item.id, item]) : []);
  const completed = hasStatuses ? statuses.filter((s) => s.status === "completed").length : 0;
  const failed = hasStatuses ? statuses.filter((s) => s.status === "error").length : 0;
  const running = hasStatuses ? statuses.filter((s) => s.status === "running").length : 0;

  let summary = "Awaiting scenario";
  if (isAnalyzing) summary = "Coordinating workflow";
  else if (hasStatuses) {
    summary = [
      `${completed} / ${AGENT_STEPS.length} completed`,
      running > 0 ? `${running} running` : null,
      failed > 0 ? `${failed} failed` : null,
    ]
      .filter(Boolean)
      .join(" · ");
  }

  const activeStep =
    AGENT_STEPS.find((step) => step.id === focusedId) ||
    (hasStatuses
      ? AGENT_STEPS.find((step) => byId.get(step.id)?.status === "error") ||
        AGENT_STEPS.find((step) => byId.get(step.id)?.status === "running")
      : null) ||
    (variant === "showcase" ? AGENT_STEPS[0] : null);
  const activeReal = activeStep ? byId.get(activeStep.id) : null;
  const activeStatus = activeStep ? normalizeAgentStatus(activeReal?.status) : null;

  return (
    <div className={`ws-pipeline-wrap ws-pipeline-wrap--${variant}`}>
      <div className="ws-pipeline-head">
        <span className="ws-mono-label">Five-agent orchestration</span>
        <span
          className={`ws-pipeline-status${
            isAnalyzing ? " is-live" : failed > 0 ? " is-failed" : hasStatuses && completed === AGENT_STEPS.length ? " is-done" : ""
          }`}
        >
          <span className="ws-pipeline-status-dot" aria-hidden="true" />
          {summary}
        </span>
      </div>

      {variant === "showcase" ? (
        <div className="ws-pipeline-stage">
          <DecisionEngineCore isActive={isAnalyzing} size={112} showCaption />
          <span className="ws-pipeline-stem" aria-hidden="true" />
        </div>
      ) : null}

      <ol className="ws-pipeline" aria-label="Five-agent workflow stages">
        {AGENT_STEPS.map((step, index) => {
          const real = byId.get(step.id);
          const status = normalizeAgentStatus(real?.status);
          const isFocused = activeStep?.id === step.id;
          return (
            <li
              key={step.id}
              className={`ws-stage is-${status.tone}${isAnalyzing ? " is-coordinating" : ""}${
                isFocused ? " is-focused" : ""
              }${step.id === "decision" ? " is-decision" : ""}`}
            >
              <button
                type="button"
                className="ws-stage-btn"
                onMouseEnter={() => setFocusedId(step.id)}
                onFocus={() => setFocusedId(step.id)}
                onClick={() => setFocusedId(step.id === focusedId && variant === "compact" ? null : step.id)}
                aria-pressed={isFocused}
                aria-label={`${step.step} ${step.label}: ${step.focus}. Status: ${status.label}.`}
              >
                <div className="ws-stage-top">
                  <span className="ws-stage-node">
                    <Icon name={step.icon} size={16} />
                    {status.tone === "running" ? (
                      <motion.span
                        className="ws-stage-pulse"
                        animate={reduced ? undefined : { opacity: [0.2, 0.85, 0.2], scale: [1, 1.32, 1] }}
                        transition={{ duration: 1.7, repeat: Infinity, ease: "easeInOut" }}
                      />
                    ) : null}
                  </span>
                  <span className="ws-stage-num">{step.step}</span>
                </div>
                <div className="ws-stage-copy">
                  <strong>{step.short}</strong>
                  <span className="ws-stage-focus">{step.focus}</span>
                </div>
                <span className={`ws-stage-status is-${status.tone}`}>
                  {status.tone === "completed" ? <Icon name="check" size={10} /> : null}
                  {status.label}
                </span>
              </button>
              {index < AGENT_STEPS.length - 1 ? (
                <span
                  className={`ws-stage-connector${status.tone === "completed" ? " is-completed" : ""}${
                    status.tone === "failed" ? " is-failed" : ""
                  }`}
                  aria-hidden="true"
                >
                  {isAnalyzing && !reduced ? (
                    <motion.span
                      className="ws-stage-flow"
                      animate={{ x: ["-120%", "260%"] }}
                      transition={{
                        duration: 1.9,
                        delay: index * 0.24,
                        repeat: Infinity,
                        ease: "easeInOut",
                      }}
                    />
                  ) : null}
                </span>
              ) : null}
            </li>
          );
        })}
      </ol>

      {activeStep ? (
        <div className="ws-stage-inspector" role="region" aria-live="polite">
          <div className="ws-stage-inspector-head">
            <span className="ws-stage-inspector-step">{activeStep.step}</span>
            <strong>{activeStep.label}</strong>
            <span className={`ws-stage-inspector-tag is-${activeStatus.tone}`}>
              {activeStatus.label}
            </span>
          </div>
          <p>
            {activeReal?.message
              ? activeReal.message
              : activeStep.detail}
          </p>
          <span className="ws-stage-inspector-outputs">{activeStep.outputs}</span>
        </div>
      ) : null}

      {isAnalyzing ? (
        <p className="ws-pipeline-note">
          Per-agent statuses are reported by the backend when the coordinated run completes.
        </p>
      ) : null}
    </div>
  );
}

/** Professional loading skeleton shown while the workflow runs. */
export function BriefSkeleton() {
  return (
    <div className="ws-skeleton" aria-hidden="true">
      <div className="ws-skeleton-metrics">
        <span className="ws-skeleton-block" />
        <span className="ws-skeleton-block" />
        <span className="ws-skeleton-block" />
      </div>
      <div className="ws-skeleton-card">
        <span className="ws-skeleton-line is-kicker" />
        <span className="ws-skeleton-line is-wide" />
        <span className="ws-skeleton-line" />
        <span className="ws-skeleton-line is-short" />
      </div>
    </div>
  );
}

/** Short decision context from real backend fields. */
export function getDecisionSummary(result) {
  if (!result || result.review_action === "manual") return "";
  const report = result.report || {};
  const planning = result.agents?.find((agent) => agent.id === "planning")?.structured || {};
  return cleanInlineText(
    report.scenario_understanding ||
      report.problem_identification ||
      planning.scenario_summary ||
      "",
  );
}

/** Derives a risk level strictly from real backend fields — never example data. */
export function getRiskSummary(result) {
  if (!result) return null;
  const report = result.report || {};
  const evidence = result.evidence || {};
  const validation = Array.isArray(result.validation) ? result.validation : [];
  const outcome = String(result.decision_outcome || "").toLowerCase();
  const explicit = result.risk_level || report.risk_level;

  let level = "";
  let basis;
  if (typeof explicit === "string" && /^(low|medium|high)$/i.test(explicit.trim())) {
    level = explicit.trim().toLowerCase();
    basis = "Reported by the backend";
  } else if (validation.some((item) => item.severity === "error") || outcome.includes("insufficient")) {
    level = "elevated";
    basis = "Validation errors or insufficient decision outcome";
  } else if (
    validation.some((item) => item.severity === "warning") ||
    (evidence.missing || []).length > 0 ||
    outcome === "conditional"
  ) {
    level = "moderate";
    basis = "Validation warnings, missing information, or conditional outcome";
  } else {
    basis = "No structured risk level returned";
  }

  return { level, basis, assessment: report.risk_assessment || "" };
}

function toList(value, limit = 4) {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => cleanInlineText(typeof item === "string" ? item : item?.risk || item?.finding || item?.name || ""))
    .filter(Boolean)
    .slice(0, limit);
}

/** Extracts executive sections using only real fields from the backend response. */
export function getExecutiveSections(result) {
  if (!result || result.review_action === "manual") {
    return {
      summary: "",
      findings: [],
      alternatives: [],
      uncertainties: [],
      nextActions: [],
      humanReview: false,
      reviewReason: "",
    };
  }

  const report = result.report || {};
  const evidence = result.evidence || {};
  const agents = result.agents || [];
  const analysis = agents.find((agent) => agent.id === "analysis")?.structured || {};
  const decision = agents.find((agent) => agent.id === "decision")?.structured || {};

  const summary = cleanInlineText(
    report.executive_summary ||
      report.scenario_understanding ||
      report.problem_identification ||
      report.decision_justification ||
      decision.reason ||
      "",
  );

  const findings = [
    ...toList(evidence.facts, 3),
    ...toList(evidence.research_findings, 2),
  ].slice(0, 4);
  const alternatives = toList(
    (analysis.options || []).map((option) => option?.name || ""),
    5,
  );
  const uncertainties = [
    ...toList(evidence.missing, 3),
    ...toList(report.assumptions_and_limitations || decision.assumptions, 2),
  ].slice(0, 4);
  const nextActions = toList(report.implementation_roadmap || decision.next_steps, 4);

  return {
    summary,
    findings,
    alternatives,
    uncertainties,
    nextActions,
    humanReview: Boolean(result.requires_approval || result.approval_reason),
    reviewReason: result.approval_reason || "",
  };
}


