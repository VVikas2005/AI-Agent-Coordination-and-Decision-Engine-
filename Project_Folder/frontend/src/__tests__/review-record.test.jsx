// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import DecisionView, { ReviewRecord } from "../DecisionView";
import { reply, stubBackend } from "./helpers";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const version = (n, over) => ({
  version: n, action: "submitted", status: "pending_review", actor_username: "asha",
  created_at: "2026-01-01T10:00:00Z", recommendation: "Keep the supplier. Review in June.",
  evidence: { items: [] }, decision_outcome: "final", confidence: "low", ...over,
});
const RECORD = {
  comments: [
    { id: "c1", kind: "comment", body: "Check the contract", author_username: "Admin", author_role: "admin", shared: false, created_at: "2026-01-02T10:00:00Z" },
  ],
  versions: [
    version(1),
    version(2, { action: "edit_approve", status: "published", recommendation: "Keep the supplier. Review in March." }),
  ],
  audit_log: [
    { action: "submitted", actor_username: "asha", from_status: "", to_status: "pending_review", timestamp: "2026-01-01T10:00:00Z" },
    { action: "comment", actor_username: "Admin", from_status: "pending_review", to_status: "pending_review", reason: "Check the contract", timestamp: "2026-01-02T10:00:00Z" },
  ],
};

describe("review record", () => {
  it("compares two versions by sentence and status", () => {
    render(<ReviewRecord record={RECORD} />);
    const compare = within(screen.getByRole("group", { name: "Compare versions" }));
    expect(compare.getByText("Removed: Review in June.")).toBeTruthy();
    expect(compare.getByText("Added: Review in March.")).toBeTruthy();
    expect(compare.getByText("Added: Published")).toBeTruthy();
    expect(compare.queryByText(/Keep the supplier/)).toBeNull();
  });

  it("marks internal comments and filters the audit trail", async () => {
    const user = userEvent.setup();
    render(<ReviewRecord record={RECORD} />);
    expect(screen.getByText("Internal, hidden from the submitter")).toBeTruthy();
    const trail = () => document.querySelector(".audit-trail-list").children;
    expect(trail()).toHaveLength(2);
    await user.selectOptions(screen.getByLabelText("Show"), "status");
    expect(trail()).toHaveLength(1);
  });
});

describe("clarification answer", () => {
  const run = { id: "s1", run_id: "RUN-1", status: "needs_clarification", scenario: "Change supplier?", agents: [] };
  const record = {
    id: "s1", status: "needs_clarification", versions: [], audit_log: [],
    comments: [{ id: "q", kind: "clarification_request", body: "Which region?", author_role: "admin", shared: true, created_at: "2026-01-02T10:00:00Z" }],
  };

  it("shows the question, keeps the answer on failure, then sends it", async () => {
    let fail = true;
    const onChanged = vi.fn();
    const calls = stubBackend([
      ["GET", /\/api\/scenarios\/s1\/review/, () => reply(record)],
      ["GET", /\/api\/scenarios\/progress\//, () => reply({ events: [] })],
      ["POST", /\/api\/scenarios\/s1\/clarification/, () =>
        (fail ? reply({ detail: "Database is unavailable." }, 503) : reply({ ...record, status: "pending_review" }))],
    ]);
    const user = userEvent.setup();
    render(<DecisionView run={run} token="t" onChanged={onChanged} />);
    expect(await screen.findByText("Reviewer asks:")).toBeTruthy();
    const box = screen.getByLabelText("Your answer to the reviewer");
    await user.type(box, "The north region");
    await user.click(screen.getByRole("button", { name: "Send and return to review" }));
    expect((await screen.findByRole("alert")).textContent).toMatch("Your answer was not sent");
    expect(box.value).toBe("The north region");
    fail = false;
    await user.click(screen.getByRole("button", { name: "Send and return to review" }));
    expect(onChanged).toHaveBeenCalled();
    expect(calls.filter((c) => c.method === "POST").at(-1).body).toEqual({ response: "The north region" });
  });
});
