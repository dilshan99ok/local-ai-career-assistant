import { describe, expect, it, vi } from "vitest";
import { formatApiError, StudioApiError, updateJob } from "./api";

describe("formatApiError", () => {
  it("formats a string", () => expect(formatApiError({ detail: "Bad request" })).toBe("Bad request"));
  it("formats FastAPI validation lists with screen labels", () => expect(formatApiError({ detail: [{ loc: ["body", "state_territory"], msg: "Invalid state", type: "value_error" }, { loc: ["body", "field"], msg: "Invalid field", type: "value_error" }] })).toBe("State: Invalid state\nField: Invalid field"));
  it("formats an object and caps validation errors at five", () => expect(formatApiError({ detail: { message: "Unavailable" } })).toBe("Unavailable"));
  it("formats network errors and empty values", () => { expect(formatApiError(new Error("Network failed"))).toBe("Network failed"); expect(formatApiError({})).toBe("The request could not be completed."); });
  it("never stringifies objects as object placeholders", () => expect(formatApiError({ detail: [{ loc: ["body", "field"], msg: "Required" }, { loc: ["body", "field"], msg: "Bad" }, { loc: ["body", "field"], msg: "Bad" }, { loc: ["body", "field"], msg: "Bad" }, { loc: ["body", "field"], msg: "Bad" }, { loc: ["body", "field"], msg: "Ignored" }] })).not.toContain("[object Object]"));
  it("formats empty HTTP errors with the action and status", () => expect(formatApiError(new StudioApiError("REQUEST_FAILED", "", 500), "The request failed", "applying detected details")).toBe("Request failed (HTTP 500) while applying detected details"));
  it("normalises the exact edit payload before PATCH", async () => {
    const fetcher = vi.fn(() => Promise.resolve(new Response(JSON.stringify({ id: 1 }), { status: 200 })));
    vi.stubGlobal("fetch", fetcher);
    await updateJob(1, { title: "Role", company: "Company", location: "Melbourne", work_mode: "Unknown", state_territory: "", field: "" });
    expect(JSON.parse((fetcher.mock.calls[0] as any)[1].body as string)).toEqual({ title: "Role", company: "Company", location: "Melbourne", work_mode: "Unknown", state_territory: null, field: null });
    vi.unstubAllGlobals();
  });
});
