// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import DecisionView from "../DecisionView";
import { reply, stubBackend } from "./helpers";

window.HTMLElement.prototype.scrollIntoView = () => {};
window.scrollTo = () => {};
// jsdom has no layout engine; the workflow graph only needs these to exist.
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
beforeEach(() => window.localStorage.setItem("accessToken", "t"));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.localStorage.clear(); });

const SECRET = "Secret unpublished recommendation";
// The server already strips these; sending them proves the screen gates too.
const scenario = (status) => ({
  id: "s1", run_id: "RUN-1", status, scenario: "Change supplier?", model: "test-model",
  recommendation: SECRET, requires_approval: status !== "published",
  agents: [{ id: "planning", name: "Planning Agent", focus: "Plan", analysis: SECRET }],
  approval_reason: "Low confidence.", evidence: {}, report: {}, created_at: "2026-01-01T10:00:00Z",
});

function userBackend(status, extra = []) {
  return stubBackend([
    ...extra,
    ["GET", /^\/api\/auth\/me/, () => reply({ id: "u1", username: "asha", role: "user" })],
    ["GET", /^\/health/, () => reply({ message: "Running" })],
    ["GET", /^\/api\/agents/, () => reply([{ id: "planning", name: "Planning Agent", focus: "Plan" }])],
    ["GET", /^\/api\/runs\?/, () => reply([])],
    ["POST", /^\/api\/scenarios\/analyze/, () => reply(scenario(status))],
    ["GET", /^\/api\/scenarios\/s1$/, () => reply(scenario(status))],
  ]);
}

async function submit(user) {
  await user.type(await screen.findByLabelText("Scenario details"), "Change supplier?");
  await user.click(screen.getByRole("button", { name: /Get recommendation/ }));
}

describe("recommendations appear only after publication", () => {
  it.each([
    ["pending_review", "Waiting for administrator review"],
    ["needs_clarification", "The reviewer needs more information"],
    ["approved", "Approved, waiting to be published"],
    ["rejected", "Rejected by an administrator"],
  ])("%s is withheld", async (status, title) => {
    userBackend(status);
    const user = userEvent.setup();
    render(<App />);
    await submit(user);
    expect(await screen.findByRole("heading", { name: title })).toBeTruthy();
    expect(document.body.textContent).not.toContain(SECRET);
    await user.click(screen.getByRole("button", { name: "Agents" }));
    expect(screen.getByText("Withheld until the recommendation is published.")).toBeTruthy();
    expect(document.body.textContent).not.toContain(SECRET);
  });

  it("published is shown", async () => {
    userBackend("published");
    const user = userEvent.setup();
    render(<App />);
    await submit(user);
    expect(await screen.findByRole("heading", { name: "Executive recommendation" })).toBeTruthy();
    expect(document.body.textContent).toContain(SECRET);
  });

  it.each(["pending_review", "needs_clarification", "approved", "rejected"])(
    "the decision view withholds a %s recommendation", (status) => {
      render(<DecisionView run={{ ...scenario(status), id: undefined }} />);
      expect(document.body.textContent).not.toContain(SECRET);
    });
});

describe("recovery", () => {
  it("retries a failed analysis with the same request id", async () => {
    let attempts = 0;
    const calls = userBackend("published", [
      ["POST", /^\/api\/scenarios\/analyze/, () =>
        (++attempts === 1 ? reply({ detail: "Ollama is unavailable." }, 503) : reply(scenario("published")))],
    ]);
    const user = userEvent.setup();
    render(<App />);
    await submit(user);
    await user.click(await screen.findByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Executive recommendation" })).toBeTruthy();
    const ids = calls.filter((c) => c.path === "/api/scenarios/analyze").map((c) => c.body.request_id);
    expect(ids).toHaveLength(2);
    expect(ids[1]).toBe(ids[0]);
  });

  it("keeps the session and offers Retry when it cannot be checked", async () => {
    let fail = true;
    userBackend("published", [
      ["GET", /^\/api\/auth\/me/, () =>
        (fail ? reply({ detail: "Database is unavailable." }, 503) : reply({ id: "u1", username: "asha", role: "user" }))],
    ]);
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Your session could not be checked" });
    expect(window.localStorage.getItem("accessToken")).toBe("t");
    fail = false;
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByLabelText("Scenario details")).toBeTruthy();
  });
});
