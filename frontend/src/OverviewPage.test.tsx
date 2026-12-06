import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BarRow, OverviewPage, barWidth } from "./Dashboard";

const summary = (attention = true) => ({
  counts: { saved_jobs: 35, active_applications: 3, interviews: 1, followups_due: 2 },
  pipeline: { Saved: 1, Applied: 1, Interview: 1, Offer: 0, Rejected: 0 }, by_field: {},
  needs_attention: attention ? [
    { job_id: 1, application_id: 11, job_title: "Older role", company: "Employer A", status: "Applied", follow_up_date: "2026-12-05", due_state: "overdue", contact_name: null, contact_email: null, contact_phone: null },
    { job_id: 2, application_id: 12, job_title: "Today role", company: "Employer B", status: "Interview", follow_up_date: "2026-12-07", due_state: "today", contact_name: "Recruiter", contact_email: "recruiter@example.test", contact_phone: "0400" },
    { job_id: 3, application_id: 13, job_title: "Upcoming role", company: "Employer C", status: "Applied", follow_up_date: "2026-12-10", due_state: "upcoming", contact_name: "Recruiter C", contact_email: null, contact_phone: null },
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
    expect(screen.getAllByText("No recruiter saved").length).toBeGreaterThan(0);
    expect(screen.getByText("Follow-ups due").previousElementSibling).toHaveTextContent("2");
    expect(screen.getByText("Overdue by 2 days")).toBeInTheDocument();
    expect(screen.getByText("Due today")).toBeInTheDocument();
    expect(screen.getByText("In 3 days (10 Dec)")).not.toHaveClass("attention-date--due");
    expect(screen.getAllByRole("img").slice(0, 5).map((item) => item.getAttribute("aria-label"))).toEqual(["Saved, 1", "Applied, 1", "Interview, 1", "Offer, 0", "Rejected, 0"]);
    expect(screen.getByRole("img", { name: "Saved, 1" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Applied, 1" })).toBeInTheDocument();
    expect(screen.queryByText("Recent jobs")).not.toBeInTheDocument();
    expect(screen.getByText("Set a field on your jobs to see this trend.")).toBeInTheDocument();
  });

  it("keeps stat numbers dark in link states and amber only when follow-ups exist", async () => {
    render(<OverviewPage />);
    const followUps = await screen.findByText("Follow-ups due");
    const followUpCard = followUps.closest("a") as HTMLAnchorElement;
    expect(followUpCard).toHaveClass("metric--due");
    expect(followUpCard.querySelector("strong")).toHaveTextContent("2");
    expect(followUps).toHaveTextContent("Follow-ups due");

    const savedNumber = screen.getByText("Saved jobs").previousElementSibling!;
    expect(savedNumber).toHaveTextContent("35");

    const fetchMock = vi.mocked(fetch);
    cleanup();
    fetchMock.mockReset();
    fetchMock.mockImplementation(() => Promise.resolve(new Response(JSON.stringify({
      counts: { saved_jobs: 0, active_applications: 0, interviews: 0, followups_due: 0 },
      pipeline: { Saved: 0, Applied: 0, Interview: 0, Offer: 0, Rejected: 0 }, by_field: {}, needs_attention: [], needs_attention_total: 0,
    }), { status: 200 })));
    render(<OverviewPage />);
    const zeroFollowUps = await screen.findByText("Follow-ups due");
    expect(zeroFollowUps.closest("a")).not.toHaveClass("metric--due");
    expect(zeroFollowUps.previousElementSibling).toHaveTextContent("0");
  });

  it("calculates BarRow widths and keeps pipeline stages in order", () => {
    expect(barWidth(0, 0)).toBe("0%");
    expect(barWidth(1, 1)).toBe("100%");
    expect(barWidth(3, 10)).toBe("30%");
    const { unmount } = render(<BarRow label="Applied" count={3} largest={3} />);
    expect(screen.getByRole("img", { name: "Applied, 3" })).toBeInTheDocument();
    unmount();
  });

  it("renders the zero-job field state", async () => {
    vi.mocked(fetch).mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.startsWith("/api/dashboard/summary")) return Promise.resolve(new Response(JSON.stringify({ counts: { saved_jobs: 0, active_applications: 0, interviews: 0, followups_due: 0 }, pipeline: { Saved: 0, Applied: 0, Interview: 0, Offer: 0, Rejected: 0 }, by_field: {}, needs_attention: [], needs_attention_total: 0 }), { status: 200 }));
      if (url.startsWith("/api/applications")) return Promise.resolve(new Response("[]", { status: 200 }));
      return Promise.resolve(new Response("{}", { status: 404 }));
    });
    render(<OverviewPage />);
    expect(await screen.findByText("Add a job to get started.")).toBeInTheDocument();
  });

  it("renders stat, attention, and chart skeletons while loading", () => {
    vi.mocked(fetch).mockImplementation(() => new Promise(() => {}));
    const { container } = render(<OverviewPage />);
    expect(container.querySelectorAll(".overview-metric-skeleton")).toHaveLength(4);
    expect(container.querySelectorAll(".skeleton--row")).toHaveLength(3);
    expect(container.querySelectorAll(".overview-loading-bars")).toHaveLength(2);
  });

  it("keeps filled button links white while plain links use teal", async () => {
    render(<OverviewPage />);
    const open = (await screen.findAllByRole("link", { name: "Open" }))[0];
    expect(open).toHaveClass("button", "button--primary");
    expect(open).not.toHaveClass("plain-link");
    const addContact = screen.getByRole("link", { name: "Add contact" });
    expect(addContact).not.toHaveClass("button");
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
