import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BarRow, OverviewPage, barWidth } from "./Dashboard";

const summary = (attention = true) => ({
  counts: { saved_jobs: 35, active_applications: 3, interviews: 1, followups_due: 2 },
  pipeline: { Saved: 1, Applied: 1, Interview: 1, Offer: 0, Rejected: 0 }, by_field: {},
  needs_attention: attention ? [
    { job_id: 1, application_id: 11, job_title: "Older role", company: "Employer A", status: "Applied", follow_up_date: "2026-12-05", due_state: "overdue", contact_name: null, contact_email: null, contact_phone: null },
    { job_id: 2, application_id: 12, job_title: "Today role", company: "Employer B", status: "Interview", follow_up_date: "2026-12-07", due_state: "today", contact_name: "Recruiter", contact_email: "recruiter@example.test", contact_phone: "0400" },
  ] : [], needs_attention_total: attention ? 2 : 0,
});

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("Overview summary", () => {
  beforeEach(() => {
    window.history.replaceState({}, "", "/overview");
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.startsWith("/api/dashboard/summary")) return Promise.resolve(new Response(JSON.stringify(summary()), { status: 200 }));
      if (url.startsWith("/api/jobs")) return Promise.resolve(new Response(JSON.stringify({ items: [], total: 35 }), { status: 200 }));
      if (url.startsWith("/api/applications/") && url.includes("/follow-up")) return Promise.resolve(new Response(JSON.stringify({}), { status: 200 }));
      if (url.startsWith("/api/applications")) return Promise.resolve(new Response("[]", { status: 200 }));
      return Promise.resolve(new Response("{}", { status: 404 }));
    }));
  });

  it("renders API order, no-contact state, and amber due count", async () => {
    render(<OverviewPage />);
    expect(await screen.findByText("Older role")).toBeInTheDocument();
    expect(screen.getByText("Today role")).toBeInTheDocument();
    expect(screen.getByText("Add contact")).toBeInTheDocument();
    expect(screen.getByText("No recruiter saved")).toBeInTheDocument();
    expect(screen.getByText("Follow-ups due").previousElementSibling).toHaveTextContent("2");
    expect(screen.getByText("Overdue by 2 days")).toBeInTheDocument();
    expect(screen.getByText("Due today")).toBeInTheDocument();
    expect(screen.getAllByRole("img").slice(0, 5).map((item) => item.getAttribute("aria-label"))).toEqual(["Saved, 1", "Applied, 1", "Interview, 1", "Offer, 0", "Rejected, 0"]);
    expect(screen.getByRole("img", { name: "Saved, 1" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Applied, 1" })).toBeInTheDocument();
    expect(screen.queryByText("Recent jobs")).not.toBeInTheDocument();
    expect(screen.getByText("Set a field on your jobs to see this trend.")).toBeInTheDocument();
  });

  it("calculates BarRow widths and keeps pipeline stages in order", () => {
    expect(barWidth(0, 0)).toBe("0%");
    expect(barWidth(1, 1)).toBe("100%");
    expect(barWidth(3, 10)).toBe("30%");
    const { unmount } = render(<BarRow label="Applied" count={3} largest={3} />);
    expect(screen.getByRole("img", { name: "Applied, 3" })).toBeInTheDocument();
    unmount();
  });

  it("refetches the summary after marking followed up and shows the empty state", async () => {
    let summaryCalls = 0;
    const fetchMock = vi.mocked(fetch);
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.startsWith("/api/dashboard/summary")) { summaryCalls += 1; return Promise.resolve(new Response(JSON.stringify(summary(summaryCalls === 1)), { status: 200 })); }
      if (url.startsWith("/api/jobs")) return Promise.resolve(new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 }));
      if (url.startsWith("/api/applications/") && url.includes("/follow-up")) return Promise.resolve(new Response("{}", { status: 200 }));
      if (url.startsWith("/api/applications")) return Promise.resolve(new Response("[]", { status: 200 }));
      return Promise.resolve(new Response("{}", { status: 404 }));
    });
    render(<OverviewPage />);
    expect(await screen.findByText("Older role")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Mark followed up" })[0]);
    await waitFor(() => expect(screen.getByText("Nothing needs attention.")).toBeInTheDocument());
    expect(summaryCalls).toBe(2);
  });
});
