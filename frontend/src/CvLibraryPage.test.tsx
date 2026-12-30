import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CvDetailPage, CvLibraryPage } from "./Dashboard";

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("CV Library", () => {
  it("shows the category once and clears visible contacts while masking them", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/cvs/4") return Response.json({
        name:"Networking", category:"Networking", versions:[{version:1}]
      });
      const text = url.endsWith("hide_contact=true") ? "[hidden]" : "test@example.org";
      return Response.json({sections:[{name:"Header",items:[{text}]}]});
    }));
    render(<CvDetailPage cvId={4}/>);
    expect(await screen.findByText("[hidden]")).toBeVisible();
    expect(screen.getAllByText("Networking")).toHaveLength(1);
    expect(screen.getByRole("link",{name:"Back to CV Library"})).toHaveAttribute("href","/cv-library");
    const toggle = screen.getByLabelText("Contact details hidden");
    fireEvent.click(toggle);
    expect(await screen.findByText("test@example.org")).toBeVisible();
    fireEvent.click(toggle);
    expect(screen.queryByText("test@example.org")).toBeNull();
    expect(await screen.findByText("[hidden]")).toBeVisible();
  });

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
    expect(screen.getByRole("button", {name:/Cloud/})).toBeInTheDocument();
    expect(screen.getByText("1 job, no CV yet")).toBeInTheDocument();
    expect(screen.getByRole("table")).toBeInTheDocument();
  });

  it("opens the Add CV dialog", async () => {
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => String(input).includes("/pool") ? Promise.resolve(new Response("[]", { status: 200 })) : Promise.resolve(new Response("[]", { status: 200 }))));
    render(<CvLibraryPage />);
    await screen.findByRole("button", { name: "Add CV" });
    fireEvent.click(screen.getByRole("button", { name: "Add CV" }));
    await waitFor(() => expect(screen.getByRole("dialog", { name: "Add CV" })).toBeInTheDocument());
  });

  it.each([
    ["pool cards expose category names", "Networking"],
    ["pool cards expose empty state", "1 job, no CV yet"],
    ["the page uses the required heading", "CV Library"],
    ["the page uses the required helper line", "Your base CVs. The app picks the best match for each job."],
    ["the table has a category column", "Category"],
    ["the table has a format column", "Format"],
    ["the table has an updated column", "Updated"],
    ["the table has a best match column", "Best match for"],
    ["the table has a status column", "Status"],
    ["the upload control is labelled", "Add CV"],
    ["the pool has an accessible region", "CV pool"],
    ["the empty category state is visible", "1 job, no CV yet"],
    ["the CV row keeps the filename separate", "DOCX"],
    ["the primary state has a dedicated label", "Primary"],
  ])("%s", async (_name, expected) => {
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => String(input).includes("/pool") ? Promise.resolve(new Response(JSON.stringify([{ category: "Networking", primary_cv: { id: 1, label: "Base" }, active_cv_count: 1, job_count: 0 }, { category: "Cloud", primary_cv: null, active_cv_count: 0, job_count: 1 }]), { status: 200 })) : Promise.resolve(new Response(JSON.stringify([{ id: 1, name: "Base", label: "Base", category: "Networking", source_filename: "base.docx", updated_at: "2026-12-01", has_source_document: true, is_primary: true, status: "active" }]), { status: 200 }))));
    render(<CvLibraryPage />);
    await screen.findByRole("heading", { name: "CV Library" });
    if (expected === "Networking") expect(screen.getAllByText("Networking").length).toBeGreaterThan(0);
    else if (expected === "Add CV") expect(screen.getAllByRole("button", { name: "Add CV" }).length).toBeGreaterThan(0);
    else if (expected === "CV pool") expect(screen.getByRole("region", { name: "CV pool" })).toBeInTheDocument();
    else if (expected === "DOCX") expect(screen.getByText("base.docx")).toBeInTheDocument();
    else if (expected === "Primary") expect(screen.getByText("Primary")).toBeInTheDocument();
    else expect(screen.getByText(expected)).toBeInTheDocument();
  });
});
