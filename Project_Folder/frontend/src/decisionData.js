import { cleanInlineText } from "./WorkspaceVisuals";

export const REVIEW_STATUS = {
  pending_review: { label: "Pending", tone: "running" },
  approved: { label: "Approved", tone: "completed" },
  rejected: { label: "Rejected", tone: "failed" },
  needs_clarification: { label: "Needs clarification", tone: "pending" },
};

export const LEVELS = ["low", "medium", "high"];

export const level = (value) => {
  const text = String(value || "").toLowerCase();
  return LEVELS.includes(text) ? text : null;
};

// The API fills "medium" / "low" defaults into runs that never stored an
// assessment. That default signature is treated as "not recorded".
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
