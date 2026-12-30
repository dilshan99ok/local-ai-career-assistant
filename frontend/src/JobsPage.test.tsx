import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { JobsPage } from "./Dashboard";

const job = (id: number) => ({ id, title: `Role ${id}`, company: "Employer", location: "Melbourne, Victoria, Australia", state_territory: "VIC", work_mode: "Hybrid", application_status: "Applied", date_added: "2026-12-01", follow_up_date: null, field: "Cloud", state_conflict: false });

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

function mockJobs() {
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
    const url = new URL(String(input), "http://localhost");
    const page = Number(url.searchParams.get("page") || "1");
    const items = Array.from({ length: page === 1 ? 25 : 6 }, (_, index) => job((page - 1) * 25 + index + 1));
    return Promise.resolve(new Response(JSON.stringify({ items, total: 31 }), { status: 200 }));
  }));
}

describe("Jobs page pagination and query state", () => {
  beforeEach(() => { window.history.replaceState({}, "", "/jobs"); mockJobs(); });

  it("pages through 31 rows and resets page when a filter changes", async () => {
    window.history.replaceState({}, "", "/jobs?page=2");
    render(<JobsPage />);
    expect(await screen.findByText("Showing 26 to 31 of 31")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    expect(await screen.findByText("Showing 1 to 25 of 31")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText("Showing 26 to 31 of 31")).toBeInTheDocument();
    fireEvent.change(screen.getByRole("combobox", { name: "Filter state" }), { target: { value: "VIC" } });
    await waitFor(() => expect(new URL(window.location.href).searchParams.get("page")).toBeNull());
  });

  it("reads, writes, clears, and safely ignores invalid query values", async () => {
    window.history.replaceState({}, "", "/jobs?state=VIC&field=Cloud&sort=title&order=desc&page=2");
    render(<JobsPage />);
    expect(await screen.findByDisplayValue("VIC")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Cloud")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Title")).toBeInTheDocument();
    expect(await screen.findByRole("region", { name:"Job results" })).toHaveAttribute("tabindex","0");
    fireEvent.change(screen.getByRole("combobox", { name: "Filter application status" }), { target: { value: "Applied" } });
    await waitFor(() => expect(new URL(window.location.href).searchParams.get("status")).toBe("Applied"));
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(window.location.pathname).toBe("/jobs");
    expect(window.location.search).toBe("");
    cleanup();
    window.history.replaceState({}, "", "/jobs?sort=bogus&order=sideways&page=nope&state=bogus");
    render(<JobsPage />);
    expect(await screen.findByDisplayValue("Newest")).toBeInTheDocument();
  });
});
