import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RecruiterCard } from "./RecruiterCard";
import * as api from "./api";

vi.mock("./api", () => ({ updateApplication: vi.fn() }));
const mocked = vi.mocked(api);
const application = { id: 8, job_id: 2, job_title: "Role", company: "Company", current_status: "Applied", date_applied: null, follow_up_date: null, reminder_state: "active", contact_name: "Alex", contact_role: "Recruiter", contact_email: "alex@example.test", contact_phone: "0400 123" } as any;
afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe("RecruiterCard", () => {
  it("shows the no-application state without editable fields", () => {
    render(<RecruiterCard application={null} onSaved={vi.fn()} />);
    expect(screen.getByText("No application saved")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
  });

  it("validates email and phone while preserving typed values", async () => {
    render(<RecruiterCard application={application} onSaved={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Email" }), { target: { value: "bad" } });
    fireEvent.change(screen.getByRole("textbox", { name: "Phone" }), { target: { value: "123abc" } });
    fireEvent.click(screen.getByRole("button", { name: "Save contact" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("valid email");
    expect(screen.getByRole("textbox", { name: "Email" })).toHaveValue("bad");
    expect(mocked.updateApplication).not.toHaveBeenCalled();
  });

  it("trims and saves the contact through the application update route", async () => {
    mocked.updateApplication.mockResolvedValue({ ...application, contact_name: "New name" } as any);
    const onSaved = vi.fn();
    render(<RecruiterCard application={application} onSaved={onSaved} />);
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Name" }), { target: { value: "  New name  " } });
    fireEvent.click(screen.getByRole("button", { name: "Save contact" }));
    await waitFor(() => expect(mocked.updateApplication).toHaveBeenCalledWith(8, expect.objectContaining({ contact_name: "New name" })));
    expect(onSaved).toHaveBeenCalled();
  });
});
