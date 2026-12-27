// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { apiRequest, READ_TIMEOUT_MS, UNAUTHORIZED_EVENT } from "../api";
import { isPublished, REVIEW_STATUS, statusMeta } from "../decisionData";
import { buildMarkdownBrief } from "../briefExportUtils";
import { RUN_STATUS } from "../runStatus";
import { reply, stubBackend } from "./helpers";

afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

describe("review statuses", () => {
  it("has one vocabulary for all five", () => {
    expect(Object.keys(REVIEW_STATUS)).toEqual(
      ["pending_review", "needs_clarification", "approved", "published", "rejected"]);
    expect(RUN_STATUS).toBe(REVIEW_STATUS);
    expect(buildMarkdownBrief({ status: "approved" })).toContain("**Status:** Approved, not published");
  });

  it("never presents an unknown status as published", () => {
    expect(statusMeta("on_hold")).toEqual({ label: "on hold", tone: "pending" });
    expect(isPublished({ status: "on_hold" })).toBe(false);
  });
});

describe("apiRequest", () => {
  const unauthorized = async (token) => {
    stubBackend([["GET", /./, () => reply({ detail: "Nope." }, 401)], ["POST", /./, () => reply({ detail: "Nope." }, 401)]]);
    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);
    await expect(apiRequest("/api/x", token)).rejects.toMatchObject({ message: "Nope.", status: 401 });
    window.removeEventListener(UNAUTHORIZED_EVENT, listener);
    return listener.mock.calls.length;
  };

  it("ends the session on 401 only when a token was sent", async () => {
    expect(await unauthorized("t")).toBe(1);
    expect(await unauthorized(null)).toBe(0);
  });

  it("gives up on a read that never answers", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", (url, { signal }) => new Promise((_, reject) =>
      signal.addEventListener("abort", () => reject(new Error("aborted")))));
    const request = expect(apiRequest("/api/runs", "t")).rejects.toThrow("took too long");
    await vi.advanceTimersByTimeAsync(READ_TIMEOUT_MS);
    await request;
  });

  it("never times out a write such as an analysis", async () => {
    const fetch = vi.fn(async () => reply({ ok: true }));
    vi.stubGlobal("fetch", fetch);
    await apiRequest("/api/scenarios/analyze", "t", { method: "POST" });
    expect(fetch.mock.calls[0][1].signal).toBeUndefined();
  });
});
