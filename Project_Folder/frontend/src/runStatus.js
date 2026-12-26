// Review states returned by GET /api/runs, mapped to shared status tones.
export const RUN_STATUS = {
  approved: { label: "Completed", tone: "completed" },
  pending_review: { label: "Pending", tone: "running" },
  needs_clarification: { label: "Needs clarification", tone: "pending" },
  rejected: { label: "Rejected", tone: "failed" },
};
