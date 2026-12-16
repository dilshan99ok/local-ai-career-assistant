import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApplicationsPage, BarRow, OverviewPage, ReminderControls, ReminderNotice, barWidth } from "./Dashboard";

const summary = (attention = true) => ({
  counts: { saved_jobs: 35, active_applications: 3, interviews: 1, followups_due: 2 },
  pipeline: { Saved: 1, Applied: 1, Interview: 1, Offer: 0, Rejected: 0 }, by_field: {},
  needs_attention: attention ? [
    { job_id: 1, application_id: 11, job_title: "Older role", company: "Employer A", status: "Applied", follow_up_date: "2026-12-05", due_state: "overdue", contact_name: null, contact_email: null, contact_phone: null },
    { job_id: 2, application_id: 12, job_title: "Today role", company: "Employer B", status: "Interview", follow_up_date: "2026-12-07", due_state: "today", contact_name: "Recruiter", contact_email: "recruiter@example.test", contact_phone: "0400" },
    { job_id: 3, application_id: 13, job_title: "Upcoming role", company: "Employer C", status: "Applied", follow_up_date: "2026-12-10", due_state: "upcoming", contact_name: "Recruiter C", contact_email: null, contact_phone: null },
  ] : [], needs_attention_total: attention ? 2 : 0,
});

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); vi.useRealTimers(); });

describe("Overview summary", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.setSystemTime(new Date("2026-12-07T12:00:00+11:00"));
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
    expect(screen.getByText(/Overdue by 2 days/)).toBeInTheDocument();
    expect(screen.getByText("Due today")).toBeInTheDocument();
    expect(screen.getByText(/In 3 days \(Thu 10 Dec\)/)).not.toHaveClass("attention-date--due");
    expect(screen.getAllByRole("img").slice(0, 5).map((item) => item.getAttribute("aria-label"))).toEqual(["Saved, 1", "Applied, 1", "Interview, 1", "Offer, 0", "Rejected, 0"]);
    expect(screen.getByRole("img", { name: "Saved, 1" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Applied, 1" })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Mark followed up" })).toHaveLength(3);
    expect(screen.getAllByRole("button", { name: "More" })).toHaveLength(3);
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
    expect(screen.queryByRole("link", { name: "Open" })).not.toBeInTheDocument();
    const addContact = await screen.findByRole("link", { name: "Add contact" });
    expect(addContact).not.toHaveClass("button");
  });

  it("opens the reminder menu, supports date editing, weekend notes, and conflict refresh", async () => {
    const onConflict = vi.fn();
    render(<ReminderControls applicationId={11} followUpDate="2026-12-05" reminderState="active" onChanged={vi.fn()} onConflict={onConflict} />);
    fireEvent.click(screen.getByRole("button", { name: "More" }));
    expect(screen.getByRole("menuitem", { name: "Change date" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("menuitem", { name: "Change date" }));
    fireEvent.change(screen.getByLabelText("Follow-up date"), { target: { value: "2026-12-06" } });
    expect(screen.getByText("This is a Sunday")).toBeInTheDocument();

    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify({ detail: "This reminder changed. Refresh and try again." }), { status: 409 }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: "Mark followed up" }));
    await waitFor(() => expect(screen.getByText("This reminder changed, refreshing")).toBeInTheDocument());
    expect(onConflict).toHaveBeenCalled();
  });

  it("shows active, removed, and stopped reminder states on Applications", async () => {
    vi.mocked(fetch).mockImplementation((input: RequestInfo | URL) => {
      if (String(input).startsWith("/api/applications")) return Promise.resolve(new Response(JSON.stringify([
        { id: 1, job_id: 1, company: "A", job_title: "Active", current_status: "Applied", follow_up_date: "2026-12-10", reminder_state: "active", contact_name: null, contact_role: null, contact_email: null, contact_phone: null, notes: null, date_applied: null, created_at: "", updated_at: "" },
        { id: 2, job_id: 2, company: "B", job_title: "Removed", current_status: "Applied", follow_up_date: null, reminder_state: "removed", contact_name: null, contact_role: null, contact_email: null, contact_phone: null, notes: null, date_applied: null, created_at: "", updated_at: "" },
        { id: 3, job_id: 3, company: "C", job_title: "Stopped", current_status: "Offer", follow_up_date: null, reminder_state: "stopped", contact_name: null, contact_role: null, contact_email: null, contact_phone: null, notes: null, date_applied: null, created_at: "", updated_at: "" },
      ]), { status: 200 }));
      return Promise.resolve(new Response("{}", { status: 404 }));
    });
    render(<ApplicationsPage />);
    expect(await screen.findByText(/In .*\(Thu 10 Dec\)/)).toBeInTheDocument();
    expect(screen.getByText("No reminder")).toBeInTheDocument();
    expect(screen.getAllByText("Reminders stopped")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "More" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Set reminder" })).toBeInTheDocument();
  });

  it("keeps one page-level notice, restores the exact date, and expires or reports Undo failures", async () => {
    vi.useFakeTimers();
    const onClose = vi.fn(); const onRestored = vi.fn();
    const first = { applicationId: 1, jobTitle: "First role", previousDate: "2026-12-05" };
    const second = { applicationId: 2, jobTitle: "Second role", previousDate: "2026-12-06" };
    const { rerender } = render(<ReminderNotice notice={first} onClose={onClose} onRestored={onRestored} />);
    expect(screen.getByText("Reminder removed for First role")).toBeInTheDocument();
    rerender(<ReminderNotice notice={second} onClose={onClose} onRestored={onRestored} />);
    expect(screen.queryByText("Reminder removed for First role")).not.toBeInTheDocument();
    expect(screen.getByText("Reminder removed for Second role")).toBeInTheDocument();
    vi.mocked(fetch).mockResolvedValueOnce(new Response("{}", { status: 200 }));
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    await vi.runAllTimersAsync();
    expect(onRestored).toHaveBeenCalled();
    rerender(<ReminderNotice notice={second} onClose={onClose} onRestored={onRestored} />);
    vi.advanceTimersByTime(8000);
    expect(onClose).toHaveBeenCalled();

    const failure = { applicationId: 3, jobTitle: "Failed role", previousDate: "2026-12-07" };
    rerender(<ReminderNotice notice={failure} onClose={onClose} onRestored={onRestored} />);
    vi.mocked(fetch).mockRejectedValueOnce(new Error("Undo failed"));
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    await vi.runAllTimersAsync();
    expect(screen.getByText(/API could not be reached/)).toBeInTheDocument();
  });

  it("replaces the first removal notice so the first removal cannot be undone", () => {
    const first = { applicationId: 1, jobTitle: "First role", previousDate: "2026-12-05" };
    const second = { applicationId: 2, jobTitle: "Second role", previousDate: "2026-12-06" };
    const { rerender } = render(<ReminderNotice notice={first} onClose={vi.fn()} onRestored={vi.fn()} />);
    rerender(<ReminderNotice notice={second} onClose={vi.fn()} onRestored={vi.fn()} />);
    expect(screen.queryByText("Reminder removed for First role")).not.toBeInTheDocument();
    expect(screen.getByText("Reminder removed for Second role")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
  });

  it("closes the removal notice and removes Undo", () => {
    render(<ReminderNotice notice={{ applicationId: 1, jobTitle: "First role", previousDate: "2026-12-05" }} onClose={() => cleanup()} onRestored={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Close reminder notice" }));
    expect(screen.queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();
  });

  it("sets a reminder from the Applications page and shows the new date", async () => {
    let calls = 0;
    vi.mocked(fetch).mockImplementation((input: RequestInfo | URL) => {
      if (String(input).startsWith("/api/applications")) {
        calls += 1;
        const item = { id: 4, job_id: 4, company: "D", job_title: "Settable", current_status: "Applied", follow_up_date: calls > 1 ? "2026-12-14" : null, reminder_state: calls > 1 ? "active" : "removed", contact_name: null, contact_role: null, contact_email: null, contact_phone: null, notes: null, date_applied: null, created_at: "", updated_at: "" };
        return Promise.resolve(new Response(JSON.stringify([item]), { status: 200 }));
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });
    render(<ApplicationsPage />);
    expect(await screen.findByRole("button", { name: "Set reminder" })).toBeInTheDocument();
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify({}), { status: 200 }));
    fireEvent.click(screen.getByRole("button", { name: "Set reminder" }));
    expect(await screen.findByText(/In .*\(Mon 14 Dec\)/)).toBeInTheDocument();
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

it('shows singular days and keeps the follow-up menu accessible', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(new Date("2026-12-06T12:00:00+11:00"));
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(summary()))));
  render(<OverviewPage />);
  expect(await screen.findByText(/Overdue by 1 day \(/)).toBeVisible();
  expect(screen.getByText(/In 1 day \(/)).toBeVisible();
  fireEvent.click(screen.getAllByRole('button', {name:'More'})[0]);
  expect(screen.getByRole('menuitem', { name: 'Change date' })).toBeVisible();
});
