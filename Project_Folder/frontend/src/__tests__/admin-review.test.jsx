// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import AdminDashboard from "../AdminDashboard";
import { reply, review, stubBackend } from "./helpers";

window.HTMLElement.prototype.scrollIntoView = () => {};
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const COUNTS = { pending_review: 1, needs_clarification: 2, approved: 3, published: 4, rejected: 5 };

function backend(items, extra = []) {
  return stubBackend([
    ...extra,
    ["GET", /\/api\/admin\/reviews\/counts/, () => reply(COUNTS)],
    ["GET", /\/api\/admin\/reviews\?/, () => reply(items)],
    ["POST", /\/api\/admin\/reviews\/r1\/actions/, () => reply({ id: "r1", status: "published", review_action: "approve_ai" })],
  ]);
}

const open = () =>
  render(<AdminDashboard token="t" currentUser={{ username: "Admin", role: "admin" }} onLogout={() => {}} />);

const posts = (calls) => calls.filter((c) => c.method === "POST");
const buttonNames = () =>
  within(screen.getByRole("main")).getAllByRole("button").map((b) => b.textContent);

const ALL_ACTIONS = ["Approve AI draft", "Save edited & approve", "Publish manual", "Approve, publish later",
  "Publish", "Request clarification", "Reject", "Return to review"];

// The same table the server enforces (backend/api/routes/admin.py).
const ALLOWED = {
  pending_review: ["Approve AI draft", "Save edited & approve", "Publish manual", "Approve, publish later", "Request clarification", "Reject"],
  needs_clarification: ["Approve AI draft", "Save edited & approve", "Publish manual", "Approve, publish later", "Reject"],
  approved: ["Publish", "Reject", "Return to review"],
  published: ["Return to review"],
  rejected: ["Return to review"],
};

describe("actions offered for each review status", () => {
  it.each(Object.entries(ALLOWED))("%s", async (status, allowed) => {
    backend([review({ status })]);
    open();
    await screen.findByRole("heading", { name: "asha" });
    expect(buttonNames().filter((name) => ALL_ACTIONS.includes(name)).sort()).toEqual([...allowed].sort());
  });
});

describe("review workflow", () => {
  it("asks before publishing and sends the version that was reviewed", async () => {
    const calls = backend([review({ version: 7 })]);
    const user = userEvent.setup();
    open();
    await user.click(await screen.findByRole("button", { name: "Approve AI draft" }));
    expect(posts(calls)).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Confirm: Approve AI draft" }));
    expect(await screen.findByText("Published the AI recommendation for asha.")).toBeTruthy();
    expect(posts(calls)).toEqual([{
      method: "POST", path: "/api/admin/reviews/r1/actions",
      body: { action: "approve_ai", reason: "", expected_version: 7 },
    }]);
  });

  it("requires a reason to reject, and Cancel sends nothing", async () => {
    const calls = backend([review()]);
    const user = userEvent.setup();
    open();
    const reject = await screen.findByRole("button", { name: "Reject" });
    expect(reject.disabled).toBe(true);
    await user.type(screen.getByLabelText(/Reason or question/), "Not supported");
    await user.click(reject);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(posts(calls)).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Reject" }));
    await user.click(screen.getByRole("button", { name: "Confirm: Reject" }));
    expect(posts(calls)[0].body).toMatchObject({ action: "reject", reason: "Not supported" });
  });

  it("requests clarification without an extra step", async () => {
    const calls = backend([review()]);
    const user = userEvent.setup();
    open();
    await user.type(await screen.findByLabelText(/Reason or question/), "Which region?");
    await user.click(screen.getByRole("button", { name: "Request clarification" }));
    expect(posts(calls)[0].body).toMatchObject({ action: "request_clarification", reason: "Which region?" });
  });

  it("treats an untouched draft as the AI draft when approving to publish later", async () => {
    const calls = backend([review()]);
    const user = userEvent.setup();
    open();
    await user.click(await screen.findByRole("button", { name: "Edit AI draft" }));
    await user.click(screen.getByRole("button", { name: "Approve, publish later" }));
    expect(posts(calls)[0].body).toEqual({ action: "approve", reason: "", expected_version: 1 });
  });

  it("keeps the typed text and reports the reason when the server refuses", async () => {
    const calls = backend([review()], [
      ["POST", /actions/, () => reply({ detail: "This review changed since you opened it. Refresh and try again." }, 409)],
    ]);
    const user = userEvent.setup();
    open();
    const box = await screen.findByLabelText(/write a manual recommendation/);
    await user.type(box, "My own wording");
    const loadsBefore = calls.filter((c) => c.path.includes("status=pending_review")).length;
    await user.click(screen.getByRole("button", { name: "Publish manual" }));
    await user.click(screen.getByRole("button", { name: "Confirm: Publish manual" }));
    expect((await screen.findByRole("alert")).textContent).toMatch("changed since you opened it");
    expect(screen.getByLabelText(/write a manual recommendation/).value).toBe("My own wording");
    expect(calls.filter((c) => c.path.includes("status=pending_review")).length).toBeGreaterThan(loadsBefore);
  });
});

describe("queue and history loading", () => {
  it("shows an error with Retry, not an empty queue, and recovers", async () => {
    let fail = true;
    backend([], [
      ["GET", /status=pending_review/, () => (fail ? reply({ detail: "Database is unavailable." }, 503) : reply([review()]))],
    ]);
    const user = userEvent.setup();
    open();
    expect((await screen.findByRole("alert")).textContent).toMatch("Database is unavailable.");
    expect(screen.queryByText("There are no decisions waiting for review.")).toBeNull();
    fail = false;
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("heading", { name: "asha" })).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("opens history filtered by a status from the queue summary", async () => {
    const calls = backend([]);
    const user = userEvent.setup();
    open();
    const summary = await screen.findByRole("group", { name: "Reviews in other states" });
    await user.click(within(summary).getByRole("button", { name: /Approved, not published/ }));
    expect(await screen.findByRole("tab", { name: "Approved, not published (3)", selected: true })).toBeTruthy();
    expect(calls.some((c) => c.path === "/api/admin/reviews?status=approved&limit=100")).toBe(true);
  });
});
