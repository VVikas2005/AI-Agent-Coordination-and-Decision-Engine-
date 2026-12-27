import { cleanInlineText } from "./WorkspaceVisuals";

// The one status vocabulary for every screen, in lifecycle order.
export const REVIEW_STATUS = {
  pending_review: { label: "Pending review", tone: "running" },
  needs_clarification: { label: "Needs clarification", tone: "pending" },
  approved: { label: "Approved, not published", tone: "pending" },
  published: { label: "Published", tone: "completed" },
  rejected: { label: "Rejected", tone: "failed" },
};

// Records without a status predate review and were visible. A status this
// client does not know is shown by name and is never treated as published.
export function statusMeta(status) {
  const id = status || "published";
  return REVIEW_STATUS[id] || { label: String(id).replaceAll("_", " "), tone: "pending" };
}

// What the submitter is told while, or instead of, seeing a recommendation.
const WITHHELD = {
  pending_review: {
    title: "Waiting for administrator review",
    message: "The recommendation will appear here once an administrator publishes it.",
  },
  needs_clarification: {
    title: "The reviewer needs more information",
    message: "Answer the reviewer's question to send this decision back for review.",
  },
  approved: {
    title: "Approved, waiting to be published",
    message: "The recommendation will appear here once an administrator publishes it.",
  },
  rejected: {
    title: "Rejected by an administrator",
    message: "No recommendation was published for this scenario.",
  },
};

export const withheldNotice = (status) =>
  WITHHELD[status] || {
    title: `Review status: ${statusMeta(status).label}`,
    message: "The recommendation is withheld until an administrator publishes it.",
  };

export const ACTION_LABELS = {
  submitted: "Submitted",
  approve_ai: "Approved AI draft",
  edit_approve: "Edited & approved",
  manual: "Manual override",
  approve: "Approved, held",
  publish: "Published",
  reject: "Rejected",
  request_clarification: "Clarification requested",
  clarification_response: "Clarification answered",
  clarification_request: "Clarification request",
  rejection_reason: "Rejection reason",
  reopen: "Returned to review",
  comment: "Comment",
};

export const LEVELS = ["low", "medium", "high"];

export const level = (value) => {
  const text = String(value || "").toLowerCase();
  return LEVELS.includes(text) ? text : null;
};

// The API fills "medium" / "low" defaults into runs that never stored an
// assessment. That default signature is treated as "not recorded".
// True when the decision went to an administrator. Run history clears the
// review reason on publication, so the recorded review action counts too.
export const wasReviewed = (result) =>
  Boolean(result?.requires_approval || result?.approval_reason || result?.review_action);

export function recordedConfidence(run) {
  if (!run || run.review_action === "manual") return null;
  const a = run.confidence_assessment;
  if (a && !a.basis?.length && a.evidence_confidence === "low" && a.direction_confidence === "low") {
    return null;
  }
  return level(run.confidence);
}

export const text = (item) =>
  cleanInlineText(
    typeof item === "string"
      ? item
      : item?.item || item?.finding || item?.claim || item?.name || item?.risk || "",
  );

export const list = (value) =>
  (Array.isArray(value) ? value : value ? [value] : []).map(text).filter(Boolean);

const key = (value) => String(value).toLowerCase().replace(/\s+/g, " ").trim();

function strings(value) {
  if (typeof value === "string") return [value];
  if (value && typeof value === "object") return Object.values(value).flatMap(strings);
  return [];
}

// Names the agents whose structured output contains this exact statement.
export function agentsMentioning(claim, agents = []) {
  const target = key(claim);
  return agents
    .filter((agent) =>
      strings(agent.structured).some((value) => {
        const part = key(value);
        return part === target || (part.length >= 12 && target.startsWith(`${part} (`));
      }),
    )
    .map((agent) => agent.name);
}

const structured = (run, id) => run.agents?.find((a) => a.id === id)?.structured || {};
export const isPublished = (run) => (run?.status || "published") === "published";
export const releasable = (run) => isPublished(run) && run?.review_action !== "manual";

// Links each recorded statement to evidence by exact wording only; nothing is inferred.
export function traceClaims(run) {
  const decision = structured(run, "decision");
  const items = run.evidence?.items || [];
  const chosen = text(decision.selected_option);
  const option = (structured(run, "analysis").options || []).find((o) => key(o?.name) === key(chosen));
  const support = [...list(decision.facts_used), ...list(option?.evidence_used)].map(key);
  const linked = items.filter((item) => support.includes(key(item.claim)));
  const unmatched = support.filter((s) => !items.some((item) => key(item.claim) === s));
  const row = (kind, value) => ({
    kind, value, agents: agentsMentioning(value, run.agents),
    evidence: kind === "Decision" || kind === "Selected option" ? linked : items.filter((i) => key(i.claim) === key(value)),
  });
  return {
    rows: [
      ...list(decision.decision).map((v) => row("Decision", v)),
      ...list(chosen).map((v) => row("Selected option", v)),
      ...list(decision.next_steps).map((v) => row("Next step", v)),
    ],
    unmatched: [...new Set(unmatched)],
  };
}

export function findDisagreements(run) {
  const decision = structured(run, "decision");
  const analysis = structured(run, "analysis");
  const chosen = text(decision.selected_option);
  const preferred = text(analysis.recommended_direction);
  const found = [];
  const overlaps = (a, b) => key(a).includes(key(b)) || key(b).includes(key(a));
  if (chosen && preferred && !overlaps(chosen, preferred))
    found.push(`Analysis recommended "${preferred}", but Decision selected "${chosen}". Wording differs; check whether they mean different things.`);
  const scored = (analysis.decision_matrix?.rows || []).filter((r) => Number.isFinite(r.weighted_score));
  const best = [...scored].sort((a, b) => b.weighted_score - a.weighted_score)[0];
  const mine = scored.find((r) => key(r.name) === key(chosen));
  if (mine && best.weighted_score > mine.weighted_score)
    found.push(`Analysis scored "${best.name}" at ${best.weighted_score}, above the selected "${chosen}" at ${mine.weighted_score}.`);
  const option = (analysis.options || []).find((o) => key(o?.name) === key(chosen));
  list(option?.constraint_violations).forEach((v) => found.push(`Decision selected "${chosen}", but Analysis flagged a constraint violation: ${v}`));
  list(run.evidence?.contradictions).forEach((v) => found.push(`Research reported a contradiction: ${v}`));
  return found;
}

// A rule-based check of what is on record. It is not a probability of being right.
export function assessEvidence(run) {
  const items = run.evidence?.items || [];
  const agents = run.agents || [];
  const count = (status) => items.filter((i) => i.status === status).length;
  const verified = count("VERIFIED");
  const provided = count("USER_PROVIDED");
  const weak = items.length - verified - provided;
  const missing = run.evidence?.missing?.length || 0;
  const failed = agents.filter((a) => a.error || run.agent_statuses?.find((s) => s.id === a.id)?.status === "error").length;
  const errors = (run.validation || []).filter((v) => v.severity === "error").length;
  const conflicts = findDisagreements(run).length;
  const reasons = [
    `${verified} verified, ${provided} user-provided, ${weak} unverified or assumed evidence items`,
    `${missing} missing items, ${conflicts} conflicts, ${failed} failed agents, ${errors} validation errors`,
  ];
  if (!items.length || !agents.length) return { level: null, reasons: ["Not enough evidence or agent results to assess."] };
  const low = missing || conflicts || failed || errors || weak > verified + provided;
  return { level: low ? "low" : verified > items.length / 2 ? "high" : "medium", reasons };
}

export function snapshotOf(run) {
  const decision = structured(run, "decision");
  return {
    "Recommendation": list(run.report?.final_recommendation || run.recommendation),
    "Selected option": list(decision.selected_option),
    "Risks": [...new Set([...list(decision.risks), ...list(run.report?.immediate_risks), ...list(run.report?.long_term_risks)])],
    "Evidence": (run.evidence?.items || []).map((i) => i.claim),
    "Missing information": list(run.evidence?.missing),
  };
}

export function compare(before, after) {
  const a = snapshotOf(before);
  const b = snapshotOf(after);
  return Object.keys(b).map((title) => ({
    title,
    added: b[title].filter((v) => !a[title].map(key).includes(key(v))),
    removed: a[title].filter((v) => !b[title].map(key).includes(key(v))),
  }));
}

const sentences = (value) =>
  String(value || "")
    .replaceAll("**", "")
    .split(/\n+|(?<=[.!?])\s+/)
    .map((part) => part.trim())
    .filter(Boolean);

const difference = (a, b) => {
  const seen = new Set(b.map(key));
  return a.filter((item) => !seen.has(key(item)));
};

// Differences between two stored review versions, by exact wording.
export function compareVersions(before, after) {
  const claimsOf = (version) => (version?.evidence?.items || []).map((item) => item.claim);
  const part = (title, a, b) => ({ title, added: difference(b, a), removed: difference(a, b) });
  const value = (title, a, b) => part(title, a ? [String(a).replaceAll("_", " ")] : [], b ? [String(b).replaceAll("_", " ")] : []);
  return [
    part("Recommendation", sentences(before.recommendation), sentences(after.recommendation)),
    part("Evidence", claimsOf(before), claimsOf(after)),
    value("Status", statusMeta(before.status).label, statusMeta(after.status).label),
    value("Decision outcome", before.decision_outcome, after.decision_outcome),
    value("Confidence", before.confidence, after.confidence),
  ];
}
