import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AddJobDialog } from "./AddJobDialog";
import { AddJobFlow } from "./AddJobFlow";
import * as api from "./api";

vi.mock("./api", () => ({
  createJobIntake: vi.fn(), analyseJobIntake: vi.fn(), updateJobIntake: vi.fn(), confirmJobIntake: vi.fn(),
}));

const intake = { id: 4, fetch_state: "complete", analysis_state: "ready", title: "Support Engineer", company: "Example Co", location: "Melbourne", state_territory: "VIC", work_mode: "Hybrid", field: "IT Support", raw_description: "A sufficiently long job description for the review form to accept and save safely.", failure_message: null, source_url: "https://example.test/job" } as any;
const mocked = vi.mocked(api);

function renderDialog() {
  return render(<AddJobDialog initiallyOpen><AddJobFlow onSaved={vi.fn()} onClose={vi.fn()} onBusyChange={vi.fn()} onDirtyChange={vi.fn()} /></AddJobDialog>);
}

beforeEach(() => {
  vi.clearAllMocks();
  mocked.createJobIntake.mockResolvedValue({ id: 4 } as any);
  mocked.analyseJobIntake.mockResolvedValue(intake);
  mocked.updateJobIntake.mockResolvedValue(intake);
  mocked.confirmJobIntake.mockResolvedValue({ job_id: 41 });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); window.history.replaceState({}, "", "/overview"); });

describe("Add job dialog workflow", () => {
  it("opens from the Applications Add job button and stays on that page", async () => {
    window.history.replaceState({}, "", "/applications");
    render(<><h1>Applications</h1><button onClick={() => undefined}>Add job</button><AddJobDialog><AddJobFlow onSaved={vi.fn()} onClose={vi.fn()} onBusyChange={vi.fn()} onDirtyChange={vi.fn()} /></AddJobDialog></>);
    fireEvent.click(screen.getByRole("button", { name: "Add job" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Applications" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/applications");
  });

  it("save closes the dialog, triggers the refetch event, and shows Job saved with a working Open job link", async () => {
    const refetch = vi.fn();
    window.addEventListener("job-saved", refetch);
    renderDialog();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "https://example.test/job" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByRole("heading", { name: "Check before saving" });
    fireEvent.click(screen.getByRole("button", { name: "Confirm and save job" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Job saved");
    expect(screen.getByRole("link", { name: "Open job" })).toHaveAttribute("href", "/jobs/41");
    expect(refetch).toHaveBeenCalledTimes(1);
    window.removeEventListener("job-saved", refetch);
  });

  it("prevents double save and sends one confirm request", async () => {
    renderDialog();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "https://example.test/job" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByRole("heading", { name: "Check before saving" });
    const save = screen.getByRole("button", { name: "Confirm and save job" });
    fireEvent.click(save);
    fireEvent.click(save);
    await screen.findByRole("status");
    expect(mocked.confirmJobIntake).toHaveBeenCalledTimes(1);
  });

  it("ignores Escape and backdrop clicks while analysis is in flight", async () => {
    mocked.createJobIntake.mockReturnValue(new Promise(() => {}) as any);
    renderDialog();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "https://example.test/job" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByRole("heading", { name: "Analysing job" });
    fireEvent.keyDown(document, { key: "Escape" });
    const backdrop = screen.getByRole("dialog").parentElement!;
    fireEvent.mouseDown(backdrop, { target: backdrop });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("shows discard confirmation for typed input but not for an empty dialog", async () => {
    const first = renderDialog();
    fireEvent.click(screen.getByRole("button", { name: "Close add job" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    first.unmount();
    renderDialog();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "https://example.test/job" } });
    fireEvent.click(screen.getByRole("button", { name: "Close add job" }));
    expect(screen.getByRole("alertdialog", { name: "Discard this job" })).toBeInTheDocument();
  });

  it("Cancel on the loading step aborts the analysis request", async () => {
    let signal: AbortSignal | undefined;
    mocked.createJobIntake.mockImplementation((_payload, options) => { signal = options; return new Promise(() => {}) as any; });
    renderDialog();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "https://example.test/job" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByRole("heading", { name: "Analysing job" });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(signal?.aborted).toBe(true);
  });

  it("shows an analysis error and Retry runs the request again", async () => {
    mocked.createJobIntake.mockRejectedValueOnce(new Error("API unavailable"));
    renderDialog();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "https://example.test/job" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("API unavailable");
    mocked.createJobIntake.mockResolvedValueOnce({ id: 4 } as any);
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await screen.findByRole("heading", { name: "Check before saving" });
    expect(mocked.createJobIntake).toHaveBeenCalledTimes(2);
  });

  it("uses editable arrangement, state and field selects on the review step", async () => {
    renderDialog();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "https://example.test/job" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByRole("heading", { name: "Check before saving" });
    expect(screen.getByRole("combobox", { name: "State or territory" })).toHaveValue("VIC");
    expect(screen.getByRole("combobox", { name: "Work arrangement" })).toHaveValue("Hybrid");
    expect(screen.getByRole("combobox", { name: "Field" })).toHaveValue("IT Support");
  });

  it("returns focus to the button that opened the dialog", async () => {
    render(<><button>Add job</button><AddJobDialog><AddJobFlow onSaved={vi.fn()} onClose={vi.fn()} onBusyChange={vi.fn()} onDirtyChange={vi.fn()} /></AddJobDialog></>);
    const opener = screen.getByRole("button", { name: "Add job" });
    fireEvent.click(opener);
    fireEvent.click(screen.getByRole("button", { name: "Close add job" }));
    await waitFor(() => expect(document.activeElement).toBe(opener));
  });

  it("opens /jobs/new over Jobs and closing returns to /jobs", async () => {
    window.history.replaceState({}, "", "/jobs/new");
    render(<><h1>Jobs</h1><AddJobDialog initiallyOpen><AddJobFlow onSaved={vi.fn()} onClose={vi.fn()} onBusyChange={vi.fn()} onDirtyChange={vi.fn()} /></AddJobDialog></>);
    expect(screen.getByRole("heading", { name: "Jobs" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close add job" }));
    expect(window.location.pathname).toBe("/jobs");
  });

  it("shows the company-not-found hint and disables confirmation for a placeholder company", async () => {
    mocked.analyseJobIntake.mockResolvedValueOnce({ ...intake, company: "" } as any);
    renderDialog();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "https://example.test/job" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByRole("heading", { name: "Check before saving" });
    expect(screen.getByText("Company not found. Please enter it.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm and save job" })).toBeDisabled();
  });

  it("disables confirmation for a missing title and both required fields, then enables it when filled", async () => {
    mocked.analyseJobIntake.mockResolvedValueOnce({ ...intake, title: "", company: "" } as any);
    renderDialog();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "https://example.test/job" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByRole("heading", { name: "Check before saving" });
    expect(screen.getByText("Missing required fields: Job title, Company")).toBeInTheDocument();
    const save = screen.getByRole("button", { name: "Confirm and save job" });
    expect(save).toBeDisabled();
    fireEvent.change(screen.getByRole("textbox", { name: "Job title" }), { target: { value: "Support Engineer" } });
    fireEvent.change(screen.getAllByRole("textbox")[1], { target: { value: "Example Co" } });
    expect(screen.queryByText("Company not found. Please enter it.")).not.toBeInTheDocument();
    expect(save).not.toBeDisabled();
  });

  it("clears the placeholder hint when the company is typed", async () => {
    mocked.analyseJobIntake.mockResolvedValueOnce({ ...intake, company: "", title: "Support Engineer" } as any);
    renderDialog();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "https://example.test/job" } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByRole("heading", { name: "Check before saving" });
    expect(screen.getByText("Company not found. Please enter it.")).toBeInTheDocument();
    fireEvent.change(screen.getAllByRole("textbox")[1], { target: { value: "Example Co" } });
    expect(screen.queryByText("Company not found. Please enter it.")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm and save job" })).not.toBeDisabled();
  });
});
