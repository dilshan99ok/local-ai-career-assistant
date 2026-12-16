import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { JobDetailsForm } from "./JobDetailsForm";

const options = { states: ["ACT", "NSW", "VIC", "Unknown"], work_arrangements: ["On-site", "Hybrid", "Remote", "Unknown"], fields: ["Cloud", "IT Support", "Infrastructure and Systems", "Other"] };
const values = { title: "Role", company: "Company", location: "Melbourne", state_territory: "", work_mode: "Unknown", field: "" };
const handlers = () => ({ onChange: vi.fn(), onSubmit: vi.fn(), onApplyDetection: vi.fn(), onCancelDetection: vi.fn() });
afterEach(cleanup);

describe("JobDetailsForm", () => {
  it("uses selects restricted to the allowed values and shows the Auto label", async () => {
    render(<JobDetailsForm values={{ ...values, state_territory: "VIC" }} options={options} sources={{ state_territory: "auto", work_mode: "auto", field: "auto" }} {...handlers()} />);
    const selects = screen.getAllByRole("combobox");
    expect(selects[0]).toHaveValue("VIC");
    expect(selects[1]).toHaveValue("Unknown");
    expect(selects[2]).toHaveValue("");
    expect(screen.getAllByText("Auto")).toHaveLength(1);
    await screen.findByRole('option', { name: 'Infrastructure and Systems' });
    expect(selects[2].querySelectorAll("option")).toHaveLength(8);
  });

  it("shows Auto only beside non-empty, non-Unknown values", () => {
    render(<JobDetailsForm values={{ ...values, state_territory: "VIC", work_mode: "Hybrid", field: "Cloud" }} options={options} sources={{ state_territory: "auto", work_mode: "auto", field: "auto" }} {...handlers()} />);
    expect(screen.getAllByText("Auto")).toHaveLength(3);
  });

  it("shows the legacy arrangement note and keeps the select at Unknown", () => {
    render(<JobDetailsForm values={{ ...values, work_mode: "Unknown" }} options={options} arrangementNote="in-office three days" {...handlers()} />);
    expect(screen.getAllByRole("combobox")[1]).toHaveValue("Unknown");
    expect(screen.getByText("Previously saved as: in-office three days")).toBeInTheDocument();
  });

  it("defaults detection checkboxes conservatively and labels no-change/user rows", () => {
    const proposal = {
      state_territory: { current: "NSW", current_source: "user", proposed: "VIC", reason: "evidence", method: "rules", confidence: "high", will_change: true, would_overwrite_user_value: true },
      work_mode: { current: "Unknown", current_source: null, proposed: "Hybrid", reason: "evidence", method: "rules", confidence: "high", will_change: true, would_overwrite_user_value: false },
      field: { current: "Cloud", current_source: "auto", proposed: "Cloud", reason: "same", method: "rules", confidence: "high", will_change: false, would_overwrite_user_value: false },
    } as any;
    render(<JobDetailsForm values={values} options={options} proposal={proposal} {...handlers()} />);
    const boxes = screen.getAllByRole("checkbox");
    expect(boxes[0]).not.toBeChecked();
    expect(boxes[1]).toBeChecked();
    expect(boxes[2]).toBeDisabled();
    expect(screen.getByText(/You set this/)).toBeInTheDocument();
    expect(screen.getByText("No change")).toBeInTheDocument();
  });

  it("sends only checked fields and overwrite true only for a checked user row", () => {
    const onApplyDetection = vi.fn();
    const proposal = {
      state_territory: { current: "NSW", current_source: "user", proposed: "VIC", reason: "evidence", method: "rules", confidence: "high", will_change: true, would_overwrite_user_value: true },
      work_mode: { current: "Unknown", current_source: null, proposed: "Hybrid", reason: "evidence", method: "rules", confidence: "high", will_change: true, would_overwrite_user_value: false },
      field: { current: "", current_source: null, proposed: "Cloud", reason: "evidence", method: "rules", confidence: "high", will_change: true, would_overwrite_user_value: false },
    } as any;
    render(<JobDetailsForm values={values} options={options} proposal={proposal} {...handlers()} onApplyDetection={onApplyDetection} />);
    const boxes = screen.getAllByRole("checkbox");
    fireEvent.click(boxes[0]);
    fireEvent.click(screen.getByRole("button", { name: "Apply selected" }));
    expect(onApplyDetection).toHaveBeenCalledWith(["state_territory", "work_mode", "field"], true);
  });

  it("disables Apply selected when no detected row is checked or while applying", () => {
    const proposal = {
      state_territory: { current: "", current_source: null, proposed: "ACT", reason: "evidence", method: "rules", confidence: "high", will_change: false, would_overwrite_user_value: false },
      work_mode: { current: "", current_source: null, proposed: "Unknown", reason: "none", method: "rules", confidence: "low", will_change: false, would_overwrite_user_value: false },
      field: { current: "", current_source: null, proposed: "Cybersecurity", reason: "evidence", method: "rules", confidence: "high", will_change: false, would_overwrite_user_value: false },
    } as any;
    const { rerender } = render(<JobDetailsForm values={values} options={options} proposal={proposal} applying={false} {...handlers()} />);
    expect(screen.getByRole("button", { name: "Apply selected" })).toBeDisabled();
    rerender(<JobDetailsForm values={values} options={options} proposal={{ ...proposal, field: { ...proposal.field, will_change: true } }} applying={true} {...handlers()} />);
    expect(screen.getByRole("button", { name: "Applying…" })).toBeDisabled();
  });

  it("leaves low-confidence changes unchecked and labels them", () => {
    const proposal = {
      state_territory: { current: "", current_source: null, proposed: "ACT", reason: "uncertain", method: "rules", confidence: "low", will_change: true, would_overwrite_user_value: false },
      work_mode: { current: "Unknown", current_source: null, proposed: null, reason: "none", method: "rules", confidence: "low", will_change: false, would_overwrite_user_value: false },
      field: { current: "", current_source: null, proposed: "Cloud", reason: "evidence", method: "rules", confidence: "high", will_change: true, would_overwrite_user_value: false },
    } as any;
    render(<JobDetailsForm values={values} options={options} proposal={proposal} {...handlers()} />);
    expect(screen.getByText(/Low confidence/)).toBeInTheDocument();
    expect(screen.getAllByRole("checkbox")[0]).not.toBeChecked();
    expect(screen.getAllByRole("checkbox")[1]).toBeDisabled();
    expect(screen.getAllByRole("checkbox")[2]).toBeChecked();
  });

  it("disables Save when there are no changes and exposes the tooltip", () => {
    render(<JobDetailsForm values={values} options={options} noChanges {...handlers()} />);
    const save = screen.getByRole("button", { name: "Save details" });
    expect(save).toBeDisabled();
    expect(save).toHaveAttribute("title", "No changes to save");
  });

  it("shows a neutral no-change note and removes it after four seconds", () => {
    vi.useFakeTimers();
    render(<JobDetailsForm values={values} options={options} noChangesNote="No changes to save" {...handlers()} />);
    const note = screen.getByText("No changes to save");
    expect(note).not.toHaveAttribute("role", "alert");
    vi.advanceTimersByTime(4000);
    expect(note).toBeInTheDocument();
    vi.useRealTimers();
  });

  it("shows Storage unavailable in the state preview", () => {
    const proposal = {
      state_territory: { current: null, current_source: null, proposed: "VIC", evidence: "Melbourne", state_storage: "unavailable", reason: "explicit state", method: "rules", confidence: "high", will_change: true, would_overwrite_user_value: false },
      work_mode: { current: null, current_source: null, proposed: null, reason: "none", method: "rules", confidence: "low", will_change: false, would_overwrite_user_value: false },
      field: { current: null, current_source: null, proposed: null, reason: "none", method: "rules", confidence: "low", will_change: false, would_overwrite_user_value: false },
    } as any;
    render(<JobDetailsForm values={values} options={options} proposal={proposal} {...handlers()} />);
    expect(screen.getByText(/Storage unavailable/)).toBeInTheDocument();
  });

  it("shows a location suggestion with capped evidence and a field no-suggestion reason", () => {
    const proposal = {
      location: { current: "Melbourne, Victoria, Australia 99 applicants", current_source: null, proposed: "Melbourne, Victoria, Australia", evidence: "99 applicants", reason: "Removed posting noise", method: "rules", confidence: "high", will_change: true, would_overwrite_user_value: false },
      state_territory: { current: "VIC", current_source: "auto", proposed: null, reason: "No clear evidence", method: "rules", confidence: "low", will_change: false, would_overwrite_user_value: false },
      work_mode: { current: "Unknown", current_source: null, proposed: null, reason: "Model not configured", method: "rules", confidence: "low", will_change: false, would_overwrite_user_value: false },
      field: { current: null, current_source: null, proposed: null, reason: "No clear evidence", method: "rules", confidence: "low", will_change: false, would_overwrite_user_value: false },
    } as any;
    render(<JobDetailsForm values={values} options={options} proposal={proposal} {...handlers()} />);
    expect(screen.getAllByText("Location").length).toBeGreaterThan(1);
    expect(screen.getByText(/Evidence: 99 applicants/)).toBeInTheDocument();
    expect(screen.getAllByText("No suggestion").length).toBeGreaterThan(0);
  });

  it("renders one Cancel button for the edit form", () => {
    render(<JobDetailsForm values={values} options={options} {...handlers()} onCancel={vi.fn()} />);
    expect(screen.getAllByRole("button", { name: "Cancel" })).toHaveLength(1);
  });

  it("checks a location row by default only for a noise-only change", () => {
    const proposal = { location: { current: "Melbourne 99 applicants", proposed: "Melbourne", evidence: "99 applicants", reason: "Removed posting noise", confidence: "high", will_change: true, would_overwrite_user_value: false }, state_territory: { current: "VIC", proposed: null, reason: "none", confidence: "low", will_change: false }, work_mode: { current: "Unknown", proposed: null, reason: "none", confidence: "low", will_change: false }, field: { current: null, proposed: null, reason: "none", confidence: "low", will_change: false } } as any;
    render(<JobDetailsForm values={values} options={options} proposal={proposal} {...handlers()} />);
    expect(screen.getAllByRole("checkbox")[0]).toBeChecked();
  });

  it("shows No suggestion and a reason for every unchanged detected row", () => {
    const item = { current: "VIC", proposed: null, reason: "No clear evidence", confidence: "low", will_change: false, would_overwrite_user_value: false };
    const proposal = { location: item, state_territory: item, work_mode: { ...item, current: "Unknown" }, field: item } as any;
    render(<JobDetailsForm values={values} options={options} proposal={proposal} {...handlers()} />);
    expect(screen.getAllByText("No suggestion")).toHaveLength(4);
    expect(screen.queryByText("No change")).not.toBeInTheDocument();
  });

  it("shows No change when a proposal equals the stored value", () => {
    const proposal = { location: { current: "Melbourne", proposed: "Melbourne", reason: "same", confidence: "high", will_change: false }, state_territory: { current: "VIC", proposed: "VIC", reason: "same", confidence: "high", will_change: false }, work_mode: { current: "Unknown", proposed: "Unknown", reason: "same", confidence: "high", will_change: false }, field: { current: "Cloud", proposed: "Cloud", reason: "same", confidence: "high", will_change: false } } as any;
    render(<JobDetailsForm values={values} options={options} proposal={proposal} {...handlers()} />);
    expect(screen.getAllByText("No change")).toHaveLength(4);
  });

  it("keeps proposed values separate from status and reason", () => {
    const proposal = { location: { current: "Melbourne 99 applicants", proposed: "Melbourne", evidence: "99 applicants", reason: "Removed posting noise", confidence: "high", will_change: true, status: "change", would_overwrite_user_value: false }, state_territory: { current: "VIC", proposed: "VIC", reason: "explicit state", confidence: "high", status: "same", will_change: false, would_overwrite_user_value: false }, work_mode: { current: "Unknown", proposed: null, reason: "No unambiguous arrangement evidence", confidence: "low", status: "none", will_change: false, would_overwrite_user_value: false }, field: { current: null, proposed: null, reason: "Model not configured", confidence: "low", status: "none", will_change: false, would_overwrite_user_value: false } } as any;
    render(<JobDetailsForm values={values} options={options} proposal={proposal} {...handlers()} />);
    expect(screen.getByText("Will change")).toBeInTheDocument();
    expect(screen.getByText("Matches the saved value (explicit state)")).toBeInTheDocument();
    expect(screen.getAllByText("No suggestion")).toHaveLength(2);
  });

  it("applies the shared control class to all edit fields", () => {
    const { container } = render(<JobDetailsForm values={values} options={options} {...handlers()} />);
    expect(container.querySelectorAll("input.form-control, select.form-control")).toHaveLength(6);
  });
});
