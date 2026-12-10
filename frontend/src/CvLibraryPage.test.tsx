import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CvLibraryPage } from "./Dashboard";

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("CV Library", () => {
  it("renders the pool cards and the CV table from the API", async () => {
    window.history.replaceState({}, "", "/cv-library");
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/cvs/pool")) return Promise.resolve(new Response(JSON.stringify([
        { category: "Networking", primary_cv: { id: 1, label: "Network base" }, active_cv_count: 1, job_count: 2 },
        { category: "Cloud", primary_cv: null, active_cv_count: 0, job_count: 1 },
      ]), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify([{ id: 1, name: "Network base", label: "Network base", category: "Networking", source_filename: "base.docx", updated_at: "2026-12-01", has_source_document: true, is_primary: true, status: "active" }]), { status: 200 }));
    }));
    render(<CvLibraryPage />);
    expect((await screen.findAllByText("Network base")).length).toBeGreaterThan(0);
    expect(screen.getByText("Cloud")).toBeInTheDocument();
    expect(screen.getByText("No CV yet")).toBeInTheDocument();
    expect(screen.getByRole("table")).toBeInTheDocument();
  });

  it("opens the Add CV dialog", async () => {
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => String(input).includes("/pool") ? Promise.resolve(new Response("[]", { status: 200 })) : Promise.resolve(new Response("[]", { status: 200 }))));
    render(<CvLibraryPage />);
    await screen.findByRole("button", { name: "Add CV" });
    fireEvent.click(screen.getByRole("button", { name: "Add CV" }));
    await waitFor(() => expect(screen.getByRole("dialog", { name: "Add CV" })).toBeInTheDocument());
  });
});
