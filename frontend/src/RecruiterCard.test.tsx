import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RecruiterCard } from "./RecruiterCard";
import * as api from "./api";

vi.mock("./api", () => ({ updateApplication: vi.fn(), formatApiError: (error: Error) => error.message }));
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
    expect(await screen.findByText("Enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByText(/Use only digits/)).toBeInTheDocument();
    expect(screen.getAllByRole("textbox")[2]).toHaveValue("bad");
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

  it("keeps the general error above a separate side-by-side action row", async () => {
    mocked.updateApplication.mockRejectedValue(new Error("Could not save"));
    render(<RecruiterCard application={application} onSaved={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.click(screen.getByRole("button", { name: "Save contact" }));
    const error = await screen.findByRole("alert");
    const actions = screen.getByRole("button", { name: "Save contact" }).parentElement;
    expect(error).not.toBe(actions);
    expect(actions).toHaveClass("recruiter-form__actions");
    expect(actions?.querySelectorAll("button")).toHaveLength(2);
  });
});

it("returns to the empty recruiter state after the application is deleted", () => {
  const view = render(<RecruiterCard application={application} onSaved={vi.fn()} />);
  fireEvent.click(screen.getByRole("button", { name: "Edit" }));
  expect(screen.getByLabelText("Name")).toBeVisible();
  view.rerender(<RecruiterCard application={null} onSaved={vi.fn()} />);
  expect(screen.getByText("No application saved")).toBeVisible();
});
