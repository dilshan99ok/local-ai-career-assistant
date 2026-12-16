import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApplicationCard, APPLICATION_STATUSES } from "./ApplicationCard";

const application = () => ({ id: 7, source_application_id: null, job_id: 3, company: "Example Co", job_title: "Example role", current_status: "Applied", date_applied: null, follow_up_date: null, reminder_state: "removed" as const, contact_name: null, contact_role: null, contact_email: null, contact_phone: null, notes: "Initial note", created_at: "", updated_at: "" });

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("JOBPAGE1 application card", () => {
  it("shows Not applied yet without application fields", () => { render(<ApplicationCard application={null} onSaved={vi.fn()} onDeleted={vi.fn()} onNotice={vi.fn()} />); expect(screen.getByText("Not applied yet")).toBeInTheDocument(); expect(screen.queryByLabelText("Status")).not.toBeInTheDocument(); });
  it("disables Save when there are no changes", () => { render(<ApplicationCard application={application()} onSaved={vi.fn()} onDeleted={vi.fn()} onNotice={vi.fn()} />); expect(screen.getByRole("button", { name: "Save application" })).toBeDisabled(); });
  it("enables Save when Status changes", () => { render(<ApplicationCard application={application()} onSaved={vi.fn()} onDeleted={vi.fn()} onNotice={vi.fn()} />); fireEvent.change(screen.getByLabelText("Status"), { target: { value: "Interview" } }); expect(screen.getByRole("button", { name: "Save application" })).toBeEnabled(); });
  it("enables Save when Notes change", () => { render(<ApplicationCard application={application()} onSaved={vi.fn()} onDeleted={vi.fn()} onNotice={vi.fn()} />); fireEvent.change(screen.getByLabelText("Notes"), { target: { value: "Changed" } }); expect(screen.getByRole("button", { name: "Save application" })).toBeEnabled(); });
  it("sends only changed fields when saving", async () => { const saved = vi.fn(); vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify({ ...application(), current_status: "Interview" }), { status: 200 })))); render(<ApplicationCard application={application()} onSaved={saved} onDeleted={vi.fn()} onNotice={vi.fn()} />); fireEvent.change(screen.getByLabelText("Status"), { target: { value: "Interview" } }); fireEvent.click(screen.getByRole("button", { name: "Save application" })); await waitFor(() => expect(saved).toHaveBeenCalled()); expect(JSON.parse(vi.mocked(fetch).mock.calls[0][1]?.body as string)).toEqual({ current_status: "Interview", notes: "Initial note" }); });
  it("keeps typed values after a save error", async () => { vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify({ detail: "Save failed" }), { status: 500 })))); render(<ApplicationCard application={application()} onSaved={vi.fn()} onDeleted={vi.fn()} onNotice={vi.fn()} />); fireEvent.change(screen.getByLabelText("Notes"), { target: { value: "Typed value" } }); fireEvent.click(screen.getByRole("button", { name: "Save application" })); expect(await screen.findByRole("alert")).toHaveTextContent("Save failed"); expect(screen.getByLabelText("Notes")).toHaveValue("Typed value"); });
  it("opens delete confirmation from the shared More menu", () => { render(<ApplicationCard application={application()} onSaved={vi.fn()} onDeleted={vi.fn()} onNotice={vi.fn()} />); fireEvent.click(screen.getByRole("button", { name: "More" })); fireEvent.click(screen.getByRole("menuitem", { name: "Delete application" })); expect(screen.getByRole("dialog", { name: "Delete application" })).toHaveTextContent("The job stays saved"); });
  it("cancels delete without making a request", () => { const fetchMock = vi.fn(); vi.stubGlobal("fetch", fetchMock); render(<ApplicationCard application={application()} onSaved={vi.fn()} onDeleted={vi.fn()} onNotice={vi.fn()} />); fireEvent.click(screen.getByRole("button", { name: "More" })); fireEvent.click(screen.getByRole("menuitem", { name: "Delete application" })); fireEvent.click(screen.getByRole("button", { name: "Cancel" })); expect(screen.queryByRole("dialog", { name: "Delete application" })).not.toBeInTheDocument(); expect(fetchMock).not.toHaveBeenCalled(); });
  it("deletes the application and notifies the parent", async () => { const deleted = vi.fn(); vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(null, { status: 204 })))); render(<ApplicationCard application={application()} onSaved={vi.fn()} onDeleted={deleted} onNotice={vi.fn()} />); fireEvent.click(screen.getByRole("button", { name: "More" })); fireEvent.click(screen.getByRole("menuitem", { name: "Delete application" })); fireEvent.click(screen.getByRole("button", { name: "Delete" })); await waitFor(() => expect(deleted).toHaveBeenCalled()); });
  it("uses the shared allowed status list", () => { expect(APPLICATION_STATUSES).toEqual(["Applied", "In progress", "Interview", "Offer", "Rejected", "Withdrawn"]); });
  it("shows a neutral no-change note instead of an error", () => { render(<ApplicationCard application={application()} onSaved={vi.fn()} onDeleted={vi.fn()} onNotice={vi.fn()} />); expect(screen.getByText("No changes to save")).toBeInTheDocument(); expect(screen.queryByRole("alert")).not.toBeInTheDocument(); });
});

it("updates the job follow-up from the saved reminder response", async () => {
  const saved = vi.fn();
  const updated = { ...application(), reminder_state: "active", follow_up_date: "2028-01-06" };
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(updated))));
  render(<ApplicationCard application={application()} onSaved={saved} onDeleted={vi.fn()} onNotice={vi.fn()} />);
  fireEvent.click(screen.getByRole("button", {name: "Set reminder"}));
  await waitFor(() => expect(saved).toHaveBeenCalledWith(updated));
});
