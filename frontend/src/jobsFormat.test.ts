import { afterEach, describe, expect, it, vi } from "vitest";
import { dueLabel, formatDate, formatJobLocation } from "./Dashboard";

describe("Jobs table formatting", () => {
  afterEach(() => vi.useRealTimers());
  it("formats city and state and removes region words", () => {
    expect(formatJobLocation({ id: 1, title: "x", company: "y", location: "Bangholme, Australia, Oceania", state_territory: "VIC", application_status: "Applied" }).label).toBe("Bangholme VIC");
  });
  it("keeps a trimmed fallback when location is missing", () => {
    expect(formatJobLocation({ id: 1, title: "x", company: "y", location: "  Australia  ", state_territory: null, application_status: null }).label).toBe("Australia");
  });
  it("uses muted missing values and short dates", () => {
    expect(formatDate(null)).toBe("—");
    expect(dueLabel(null)).toBe("None");
  });
  it("labels due boundaries", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-07T12:00:00+11:00"));
    const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Australia/Sydney" }).format(new Date());
    const date = new Date(`${today}T00:00:00`);
    const offset = (days: number) => { const value = new Date(`${today}T12:00:00Z`); value.setUTCDate(value.getUTCDate() + days); return value.toISOString().slice(0, 10); };
    expect(dueLabel(today)).toBe("Due today");
    expect(dueLabel(offset(-2))).toMatch(/^Overdue by 2 days \(/);
    expect(dueLabel(offset(5))).toMatch(/^In 5 days \(/);
  });

  it.each([
    ["2026-12-07T12:00:00+11:00", "2026-12-05", "Overdue by 2 days"],
    ["2026-12-08T12:00:00+11:00", "2026-12-06", "Overdue by 2 days"],
  ])("computes overdue from the mocked date %s", (now, due, expected) => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(now));
    expect(dueLabel(due)).toMatch(new RegExp(`^${expected}`));
  });
});
