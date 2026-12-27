// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { wasReviewed } from "../decisionData";
import { reply, stubBackend } from "./helpers";

window.HTMLElement.prototype.scrollIntoView = () => {};
window.scrollTo = () => {};
// jsdom has no layout engine; the workflow graph only needs these to exist.
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
beforeEach(() => window.localStorage.setItem("accessToken", "t"));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.localStorage.clear(); });

const run = {
  run_id: "RUN-9", status: "published", scenario: "An older saved decision", model: "test-model",
  recommendation: "Saved text", agent_count: 5, agents: [], created_at: "2026-01-01T10:00:00Z",
};

function backend(extra = [], health = { status: "healthy", message: "Running" }) {
  return stubBackend([
    ...extra,
    ["GET", /^\/api\/auth\/me/, () => reply({ id: "u1", username: "asha", role: "user" })],
    ["GET", /^\/health/, () => reply(health)],
    ["GET", /^\/api\/agents/, () => reply([{ id: "planning", name: "Planning Agent", focus: "Plan" }])],
    ["GET", /^\/api\/runs\?/, () => reply([run])],
    ["GET", /^\/api\/runs\/RUN-9/, () => reply(run)],
  ]);
}

describe("reliability", () => {
  it("shows a database outage in the header", async () => {
    backend([], { status: "degraded", message: "Running" });
    render(<App />);
    expect(await screen.findByText("Database unavailable")).toBeTruthy();
  });

  it("opens a saved run on Decisions while an analysis is running", async () => {
    backend([["POST", /^\/api\/scenarios\/analyze/, () => new Promise(() => {})]]);
    const user = userEvent.setup();
    render(<App />);
    await user.type(await screen.findByLabelText("Scenario details"), "Change supplier?");
    await user.click(screen.getByRole("button", { name: /Get recommendation/ }));
    await user.click(screen.getByRole("button", { name: /^History/ }));
    await user.click(await screen.findByRole("button", { name: /RUN-9/ }));
    expect(await screen.findByRole("heading", { name: "Decisions" })).toBeTruthy();
  });

  it("treats a recorded review action as reviewed", () => {
    expect(wasReviewed({ requires_approval: false, approval_reason: "", review_action: "approve_ai" })).toBe(true);
    expect(wasReviewed({ requires_approval: false, approval_reason: null, review_action: null })).toBe(false);
  });
});
