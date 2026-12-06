import { describe, expect, it } from "vitest";
import { dueLabel, formatDate, formatJobLocation } from "./Dashboard";

describe("Jobs table formatting", () => {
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
    const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Australia/Sydney" }).format(new Date());
    const date = new Date(`${today}T00:00:00`);
    const offset = (days: number) => { const value = new Date(`${today}T12:00:00Z`); value.setUTCDate(value.getUTCDate() + days); return value.toISOString().slice(0, 10); };
    expect(dueLabel(today)).toBe("Due today");
    expect(dueLabel(offset(-2))).toMatch(/^Overdue by 2 days \(/);
    expect(dueLabel(offset(5))).toMatch(/^In 5 days \(/);
  });
});
