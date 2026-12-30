import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { TailoringDraft, TailoringSuggestion } from "./types";

const snapshot = {
  state: "ready",
  job: { id: 1, title: "Support Engineer", company: "Example Health", location: "Melbourne, VIC", application_status: "Applied" },
  recommended_cv: { id: 7, name: "Support CV", target_domain: "IT Support", source_type: "DOCX", source_filename: "support.docx", explanation: "This CV contains the strongest verified support evidence." },
  evidence_measure: { label: "Required criteria demonstrated", value: 50, numerator: 1, denominator: 2, available: true, note: "Saved criterion evidence; this is not a hiring prediction." },
  keyword_measure: { label: "Skill coverage · term detection", value: 50, numerator: 1, denominator: 2, available: true, note: "Deterministic term coverage; it does not demonstrate experience." },
  keyword_terms: [{ label: "Microsoft 365", state: "matched" }, { label: "Active Directory", state: "missing" }],
  sections: [{ name: "Skills", items: [{ type: "Detail", text: "Productivity support: Microsoft 365 administration and user support.", edit_state: "source" }] }],
  warnings: [], review_saved_at: "2026-01-02 09:00:00",
};

const suggestion: TailoringSuggestion = {
  id: "suggestion-1", criterion_id: "c1", section_name: "Skills", item_index: 0,
  original_text: "Productivity support: Microsoft 365 administration and user support.",
  proposed_text: "Microsoft 365 administration and user support.",
  current_text: "Microsoft 365 administration and user support.",
  job_target: "Support production systems", reason: "The source passage directly supports this wording.",
  evidence_text: "Productivity support: Microsoft 365 administration and user support.", evidence_location: "Skills",
  clarification: null, support_state: "supported", action_state: "pending", export_state: "ready",
  export_reason: "The exact passage maps to one safely editable DOCX text run.",
  review_required: false, review_note: null,
};

function draft(actionState: TailoringSuggestion["action_state"] = "pending"): TailoringDraft {
  return {
    id: 4, job_id: 1, source_profile_id: 7, source_text_sha256: "hash",
    suggestions: [{ ...suggestion, action_state: actionState }],
    preview_sections: [{ name: "Skills", items: [{ type: "Detail", text: suggestion.current_text, edit_state: actionState === "accepted" ? "accepted" : "pending" }] }],
    download_available: actionState === "accepted",
    download_message: actionState === "accepted" ? "1 approved edit can be applied to a protected copy of the source DOCX." : "Accept at least one supported DOCX edit to enable download.",
    created_at: "2026-12-02T00:00:00Z", updated_at: "2026-12-02T00:00:00Z",
  };
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("job-specific tailoring studio", () => {
  it("omits a pending list shuffle but keeps the reviewed card available", async () => {
    const shuffled = {...suggestion,original_text:"DNS, DHCP and VPN.",current_text:"VPN, DNS and DHCP."};
    const data = {...draft(), suggestions:[
      {...shuffled,id:"pending",job_target:"Reordered list"},
      {...shuffled,id:"saved",job_target:"Saved choice",action_state:"accepted"}
    ]};
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      return new Response(JSON.stringify(url.endsWith("/studio") ? snapshot : url.endsWith("/draft") ? data : snapshot.job));
    }));
    render(<App />);
    fireEvent.click(await screen.findByRole("button",{name:/Saved choice/}));
    expect(screen.getByRole("button",{name:"Reopen"})).toBeVisible();
    expect(screen.queryByText("Reordered list")).toBeNull();
    expect(screen.getByText("0 pending · 1 accepted")).toBeVisible();
  });
  it("highlights only changed words when expanding a suggestion and preserves technical names", async () => {
    const change = {...suggestion, job_target:"Technical revision",
      original_text:"Used C++ and TCP/IP in a lab.",
      current_text:"Tested C++ and TCP/IP in a lab."};
    const data = {...draft(), suggestions:[suggestion, {...change,id:"tech"}]};
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      return new Response(JSON.stringify(url.endsWith("/studio") ? snapshot : url.endsWith("/draft") ? data : snapshot.job));
    }));
    render(<App />);
    fireEvent.click(await screen.findByRole("button",{name:/Technical revision/}));
    const removed = screen.getByText("Used",{selector:"del"});
    const added = screen.getByText("Tested",{selector:"ins"});
    expect(removed).toBeVisible();
    expect(added).toBeVisible();
    expect(removed.parentElement?.textContent).toBe(change.original_text);
    expect(added.parentElement?.textContent).toBe(change.current_text);
    expect(added.parentElement?.querySelectorAll("ins")).toHaveLength(1);
    expect(removed.parentElement?.querySelectorAll("del")).toHaveLength(1);
  });

  it("opens plain editable wording and restores the highlights on cancel", async () => {
    const data = {...draft(), suggestions:[{...suggestion,original_text:"Supported users.",current_text:"Supported DNS users."}]};
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      return new Response(JSON.stringify(url.endsWith("/studio") ? snapshot : url.endsWith("/draft") ? data : snapshot.job));
    }));
    render(<App />);
    fireEvent.click(await screen.findByRole("button",{name:"Edit"}));
    expect(screen.getByRole("textbox")).toHaveValue("Supported DNS users.");
    fireEvent.change(screen.getByRole("textbox"),{target:{value:"New draft"}});
    fireEvent.click(screen.getByRole("button",{name:/Cancel/}));
    expect(screen.getByText("DNS",{selector:"ins"})).toBeVisible();
    expect(screen.queryByRole("textbox")).toBeNull();
  });
  it("opens the first pending change and preserves edits across independent disclosures", async () => {
    const data = {...draft(), suggestions:[
      {...suggestion, id:"done", job_target:"Earlier change", action_state:"accepted"},
      {...suggestion, id:"next", job_target:"Next change"},
    ]};
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      return new Response(JSON.stringify(url.endsWith("/studio") ? snapshot : url.endsWith("/draft") ? data : snapshot.job));
    }));
    render(<App />);
    const earlier = await screen.findByRole("button", {name:/Earlier change/});
    const next = screen.getByRole("button", {name:/Next change/});
    expect(earlier).toHaveAttribute("aria-expanded","false");
    expect(next).toHaveAttribute("aria-expanded","true");
    fireEvent.click(screen.getByRole("button",{name:"Edit"}));
    fireEvent.change(screen.getByRole("textbox"),{target:{value:"Draft revision"}});
    fireEvent.click(next);
    expect(screen.queryByRole("textbox")).toBeNull();
    fireEvent.click(earlier);
    expect(screen.getByRole("button",{name:"Reopen"})).toBeVisible();
    fireEvent.click(next);
    expect(screen.getByRole("textbox")).toHaveValue("Draft revision");
    expect(screen.getByRole("button",{name:"Reopen"})).toBeVisible();
  });
  beforeEach(() => window.history.replaceState({}, "", "/?job=1"));
  it("requests AI focus only on click and keeps training out of the missing list", async () => {
    const score = {score:50, matched:1, total:1, exact:0, present:[], related:["Technical Support"], missing:[]};
    const data = {...draft(), optimisation:{before:score, after:score, answers:{}, ai_available:true, training:["Hardware"]}};
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (input:RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/optimise")) {
        calls.push(url);
        return new Response(JSON.stringify({...data, suggestions:[]}));
      }
      return new Response(JSON.stringify(url.endsWith("/studio") ? snapshot : url.endsWith("/draft") ? data : snapshot.job));
    }));
    render(<App />);
    fireEvent.click(await screen.findByText("Training · excluded from score"));
    expect(screen.getByText("Hardware")).toBeVisible();
    expect(screen.getByText("Missing · 0")).toBeVisible();
    expect(calls).toHaveLength(0);
    fireEvent.click(screen.getByRole("button",{name:"Optimise CV with AI"}));
    expect(await screen.findByText("No targeted edit yet")).toBeVisible();
    expect(calls).toEqual(["/api/jobs/1/draft/optimise"]);
  });

  it("loads separate measures and terms, then accepts a supported proposal in the preview", async () => {
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/jobs/1")) return Promise.resolve(new Response(JSON.stringify(snapshot.job)));
      if (url.endsWith("/studio")) return Promise.resolve(new Response(JSON.stringify(snapshot), { status: 200 }));
      if (url.endsWith("/draft") && (!init?.method || init.method === "GET")) return Promise.resolve(new Response(JSON.stringify(draft()), { status: 200 }));
      if (url.includes("/suggestions/") && init?.method === "PATCH") return Promise.resolve(new Response(JSON.stringify(draft("accepted")), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify({ code: "NOT_FOUND", message: "Unexpected request" }), { status: 404 }));
    }));

    render(<App />);
    expect(screen.getByRole("link", { name: "Tailor CV" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByText("Opening tailoring workspace")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Support Engineer" })).toBeInTheDocument();
    expect(screen.getByText("Required criteria demonstrated")).toBeInTheDocument();
    expect(screen.getByText("Skill coverage · term detection")).toBeInTheDocument();
    expect(screen.getByText("Microsoft 365")).toBeInTheDocument();
    expect(screen.getByText("Active Directory")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Suggested changes" })).toBeInTheDocument();
    const help = screen.getByText("About this preview");
    expect(help.parentElement).not.toHaveAttribute("open");
    fireEvent.click(help);
    expect(help.parentElement).toHaveAttribute("open");
    expect(screen.getByRole("button", { name: "Download tailored DOCX" })).toBeDisabled();
    expect(screen.getByText("Original")).toBeInTheDocument();
    expect(screen.getByText("Proposed")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Accept" }));
    expect(await screen.findByRole("button", { name: "Reopen" })).toBeInTheDocument();
    expect(screen.getByText(/1 accepted/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download tailored DOCX" })).toBeEnabled();
  });

  it("keeps download locked until Word verifies the exact edit", async () => {
    vi.stubGlobal("fetch",vi.fn(async (input:RequestInfo|URL)=>{
      const url=String(input);
      if(url.endsWith("/studio")) return Response.json(snapshot);
      if(url.endsWith("/draft")) return Response.json({...draft("accepted"),layout_check:true,download_available:false});
      if(url.endsWith("/layout")) return Response.json({...draft("accepted"),verified_pages:2});
      return Response.json(snapshot.job);
    }));
    render(<App/>);
    const check=await screen.findByText("Check Word layout");
    expect(screen.getByText("Download tailored DOCX")).toBeDisabled();
    fireEvent.click(check);
    await waitFor(()=>expect(screen.getByText("Download tailored DOCX")).toBeEnabled());
  });

  it("opens with an idle unavailable download and sends no export request", async () => {
    const requests: string[] = [];
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      requests.push(url);
      if (url.endsWith("/api/jobs/1")) return Promise.resolve(new Response(JSON.stringify(snapshot.job)));
      if (url.endsWith("/studio")) return Promise.resolve(new Response(JSON.stringify(snapshot), { status: 200 }));
      if (url.endsWith("/draft")) return Promise.resolve(new Response(JSON.stringify(draft()), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify({ code: "NOT_FOUND", message: "Unexpected request" }), { status: 404 }));
    }));

    render(<App />);
    const button = await screen.findByRole("button", { name: "Download tailored DOCX" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "false");
    expect(screen.getByText("Accept at least one supported DOCX edit to enable download.")).toBeInTheDocument();
    expect(requests.sort()).toEqual(["/api/jobs/1", "/api/jobs/1/draft", "/api/jobs/1/studio"]);
  });

  it("shows progress only for a requested export and clears it after success", async () => {
    let finishDownload: ((response: Response) => void) | undefined;
    const downloadResponse = new Promise<Response>((resolve) => { finishDownload = resolve; });
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/jobs/1")) return Promise.resolve(new Response(JSON.stringify(snapshot.job)));
      if (url.endsWith("/studio")) return Promise.resolve(new Response(JSON.stringify(snapshot), { status: 200 }));
      if (url.endsWith("/draft")) return Promise.resolve(new Response(JSON.stringify(draft("accepted")), { status: 200 }));
      if (url.endsWith("/draft/download")) return downloadResponse;
      return Promise.resolve(new Response(JSON.stringify({ code: "NOT_FOUND", message: "Unexpected request" }), { status: 404 }));
    });
    vi.stubGlobal("fetch", fetchMock);
    Object.defineProperty(URL, "createObjectURL", { configurable: true, value: vi.fn(() => "blob:test") });
    Object.defineProperty(URL, "revokeObjectURL", { configurable: true, value: vi.fn() });
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);

    render(<App />);
    const button = await screen.findByRole("button", { name: "Download tailored DOCX" });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    fireEvent.click(button);
    expect(screen.getByRole("button", { name: "Preparing DOCX…" })).toHaveAttribute("aria-busy", "true");
    expect(fetchMock).toHaveBeenCalledWith("/api/jobs/1/draft/download", expect.objectContaining({ signal: expect.any(AbortSignal) }));

    finishDownload?.(new Response(new Blob(["docx"]), { status: 200, headers: { "Content-Disposition": "attachment; filename*=UTF-8''tailored.docx" } }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Download tailored DOCX" })).toHaveAttribute("aria-busy", "false"));
  });

  it("cancels an active export when the tailoring component reloads or unmounts", async () => {
    let exportSignal: AbortSignal | undefined;
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/jobs/1")) return Promise.resolve(new Response(JSON.stringify(snapshot.job)));
      if (url.endsWith("/studio")) return Promise.resolve(new Response(JSON.stringify(snapshot), { status: 200 }));
      if (url.endsWith("/draft")) return Promise.resolve(new Response(JSON.stringify(draft("accepted")), { status: 200 }));
      if (url.endsWith("/draft/download")) {
        exportSignal = init?.signal ?? undefined;
        return new Promise<Response>(() => undefined);
      }
      return Promise.resolve(new Response(JSON.stringify({ code: "NOT_FOUND", message: "Unexpected request" }), { status: 404 }));
    }));

    const view = render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Download tailored DOCX" }));
    expect(screen.getByRole("button", { name: "Preparing DOCX…" })).toHaveAttribute("aria-busy", "true");
    expect(exportSignal?.aborted).toBe(false);
    view.unmount();
    expect(exportSignal?.aborted).toBe(true);
  });

  it("keeps unsupported exports idle and clears progress after an export error", async () => {
    const unsupported = draft("accepted");
    unsupported.download_available = false;
    unsupported.download_message = "The accepted edit cannot be mapped safely to one DOCX text run. Review it manually.";
    let servedUnsupported = true;
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/jobs/1")) return Promise.resolve(new Response(JSON.stringify(snapshot.job)));
      if (url.endsWith("/studio")) return Promise.resolve(new Response(JSON.stringify(snapshot), { status: 200 }));
      if (url.endsWith("/draft")) return Promise.resolve(new Response(JSON.stringify(servedUnsupported ? unsupported : draft("accepted")), { status: 200 }));
      if (url.endsWith("/draft/download")) return Promise.resolve(new Response(JSON.stringify({ code: "DOCX_EXPORT_FAILED", message: "The protected DOCX copy could not be prepared." }), { status: 409 }));
      return Promise.resolve(new Response(JSON.stringify({ code: "NOT_FOUND", message: "Unexpected request" }), { status: 404 }));
    }));

    const view = render(<App />);
    let button = await screen.findByRole("button", { name: "Download tailored DOCX" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "false");
    expect(screen.getByText(/cannot be mapped safely/)).toBeInTheDocument();

    view.unmount();
    servedUnsupported = false;
    render(<App />);
    button = await screen.findByRole("button", { name: "Download tailored DOCX" });
    fireEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent("The protected DOCX copy could not be prepared.");
    expect(screen.getByRole("button", { name: "Download tailored DOCX" })).toHaveAttribute("aria-busy", "false");
  });

  it("shows why a revalidated legacy suggestion requires review", async () => {
    const revalidated = draft();
    revalidated.suggestions = [{
      ...suggestion,
      support_state: "needs_input",
      proposed_text: suggestion.original_text,
      current_text: suggestion.original_text,
      review_required: true,
      review_note: "Review required: the saved evidence does not establish the requested depth. The previous accepted/generated state was preserved in suggestion history.",
      clarification: "What Microsoft 365 administration tasks did you perform?",
    }];
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/jobs/1")) return Promise.resolve(new Response(JSON.stringify(snapshot.job)));
      if (url.endsWith("/studio")) return Promise.resolve(new Response(JSON.stringify(snapshot), { status: 200 }));
      if (url.endsWith("/draft")) return Promise.resolve(new Response(JSON.stringify(revalidated), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify({ code: "NOT_FOUND", message: "Unexpected request" }), { status: 404 }));
    }));

    render(<App />);
    expect(await screen.findByText("Review required before this wording can be used.")).toBeInTheDocument();
    expect(screen.getByText(/previous accepted\/generated state was preserved/i)).toBeInTheDocument();
    expect(screen.getByText(/What Microsoft 365 administration tasks did you perform/)).toBeInTheDocument();
  });
});

describe("jobs and Add Job journey", () => {
  beforeEach(() => window.history.replaceState({}, "", "/jobs"));

  it("opens the job overview for an old CV deep link", async () => {
    window.history.replaceState({}, "", "/jobs/1/cv");
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/jobs/1") return Promise.resolve(new Response(JSON.stringify({ id: 1, title: "Example role", company: "Example employer", location: "Sydney", application_status: "Applied", state_territory: "NSW", work_mode: "Hybrid", source_url: null, raw_description: "Requirements" }), { status: 200 }));
      if (url === "/api/jobs/1/analysis") return Promise.resolve(new Response(JSON.stringify({ job_id: 1, state: "not_assessed", source_hash: "x", criteria: [], locations: [], work_arrangement: "Hybrid", work_rights: [], user_confirmed: false, analysed_at: null }), { status: 200 }));
      if (url === "/api/applications") return Promise.resolve(new Response("[]", { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify({ code: "NOT_FOUND", message: "Unexpected request" }), { status: 404 }));
    }));

    render(<App />);
    expect(await screen.findByRole("heading", { name: "Job details" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Job navigation" }).querySelector('a[aria-current="page"]')).toHaveTextContent("Overview");
    expect(screen.queryByText("Review CV")).not.toBeInTheDocument();
  });

  it("saves a URL intake only after review and opens the saved job", async () => {
    const requests: Array<{ url: string; method: string }> = [];
    let saved = false;
    const intake = {
      id: 9, input_method: "url", source_url: "https://jobs.example.test/network", source_text: null,
      fetch_state: "succeeded", analysis_state: "ready", failure_code: null, failure_message: null,
      title: "Network Support Officer", company: "Synthetic Health", location: "Sydney, NSW",
      work_mode: "Hybrid", raw_description: "Support network services and hospital users.",
      confirmed_job_id: null, created_at: "2026-12-03T00:00:00Z", updated_at: "2026-12-03T00:00:00Z",
    };
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input); const method = init?.method ?? "GET"; requests.push({ url, method });
      if (url.split("?")[0] === "/api/jobs" && !saved) return Promise.resolve(new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 }));
      if (url === "/api/job-intakes" && method === "POST") return Promise.resolve(new Response(JSON.stringify({ ...intake, fetch_state: "pending", analysis_state: "pending", title: "", company: "", location: "", work_mode: "", raw_description: "" }), { status: 201 }));
      if (url === "/api/job-intakes/9/analyse") return Promise.resolve(new Response(JSON.stringify(intake), { status: 200 }));
      if (url === "/api/job-intakes/9") return Promise.resolve(new Response(JSON.stringify(intake), { status: 200 }));
      if (url === "/api/job-intakes/9/confirm") { saved = true; return Promise.resolve(new Response(JSON.stringify({ job_id: 41 }), { status: 200 })); }
      if (url === "/api/jobs/41") return Promise.resolve(new Response(JSON.stringify({ id: 41, title: intake.title, company: intake.company, location: intake.location, work_mode: intake.work_mode, source_url: intake.source_url, raw_description: intake.raw_description, application_status: null }), { status: 200 }));
      if (url === "/api/jobs/41/analysis") return Promise.resolve(new Response(JSON.stringify({ job_id: 41, state: "not_assessed", source_hash: "", criteria: [], locations: [], work_arrangement: "Unclear", work_rights: [], user_confirmed: false, analysed_at: null }), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify({ code: "NOT_FOUND", message: "Unexpected request" }), { status: 404 }));
    }));

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Add job" }));
    fireEvent.change(screen.getByRole("textbox", { name: /Job URL/ }), { target: { value: intake.source_url } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByRole("heading", { name: "Check before saving" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", {name: "State or territory"})).toHaveDisplayValue("Not set");
    expect(screen.getByDisplayValue("Network Support Officer")).toBeInTheDocument();
    expect(requests.some((request) => request.url === "/api/job-intakes/9/confirm")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Confirm and save job" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Job saved");
    expect(screen.getByRole("link", { name: "Open job" })).toHaveAttribute("href", "/jobs/41");
  });

  it("keeps a failed URL intake and continues with pasted text", async () => {
    const sourceUrl = "https://blocked.example.test/job";
    let stage = "create";
    const failed = { id: 11, input_method: "url", source_url: sourceUrl, source_text: null, fetch_state: "failed", analysis_state: "failed", failure_code: "URL_RETRIEVAL_FAILED", failure_message: "The job page could not be retrieved.", title: "", company: "", location: "", work_mode: "", raw_description: "", confirmed_job_id: null, created_at: "2026-12-03T00:00:00Z", updated_at: "2026-12-03T00:00:00Z" };
    const ready = { ...failed, input_method: "text", source_text: "Job Title: Analyst", fetch_state: "not_needed", analysis_state: "ready", failure_code: null, failure_message: null, title: "Service Desk Analyst", company: "Fallback Co", location: "Brisbane, QLD", raw_description: "Resolve incidents and support end users across the business." };
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input); const method = init?.method ?? "GET";
      if (url.split("?")[0] === "/api/jobs") return Promise.resolve(new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 }));
      if (url === "/api/job-intakes" && method === "POST") return Promise.resolve(new Response(JSON.stringify({ ...failed, fetch_state: "pending", analysis_state: "pending" }), { status: 201 }));
      if (url === "/api/job-intakes/11/analyse") { const response = stage === "create" ? failed : ready; stage = "ready"; return Promise.resolve(new Response(JSON.stringify(response), { status: 200 })); }
      if (url === "/api/job-intakes/11" && method === "PATCH") { stage = "fallback"; return Promise.resolve(new Response(JSON.stringify({ ...failed, input_method: "text", analysis_state: "pending" }), { status: 200 })); }
      if (url === "/api/job-intakes/11" && method === "GET") return Promise.resolve(new Response(JSON.stringify(ready), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify({ code: "NOT_FOUND", message: "Unexpected request" }), { status: 404 }));
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Add job" }));
    fireEvent.change(screen.getByRole("textbox", { name: /Job URL/ }), { target: { value: sourceUrl } });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByText(sourceUrl)).toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox", { name: /Job description/ }), { target: { value: "Job Title: Service Desk Analyst\nCompany: Fallback Co\nResolve incidents and support end users across the business." } });
    fireEvent.click(screen.getByRole("button", { name: "Analyse pasted description" }));
    expect(await screen.findByDisplayValue("Service Desk Analyst")).toBeInTheDocument();
  });

  it("replaces an endless jobs spinner with a retryable API timeout", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", vi.fn((_input: RequestInfo | URL, init?: RequestInit) => new Promise<Response>((_resolve, reject) => {
      init?.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")), { once: true });
    })));
    try {
      render(<App />);
      expect(screen.getByText("Loading jobs")).toBeInTheDocument();
      await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
      expect(screen.getByRole("alert")).toHaveTextContent("The v2 API did not respond");
      expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("application loading", () => {
  beforeEach(() => window.history.replaceState({}, "", "/applications"));

  it("shows a retryable error instead of an endless applications spinner", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", vi.fn((_input: RequestInfo | URL, init?: RequestInit) => new Promise<Response>((_resolve, reject) => {
      init?.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")), { once: true });
    })));
    try {
      render(<App />);
      expect(screen.getByText("Loading applications")).toBeInTheDocument();
      await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
      expect(screen.getByRole("alert")).toHaveTextContent("The v2 API did not respond");
      expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("optimisation workspace", () => {
  beforeEach(() => {
    window.history.replaceState({}, "", "/?job=1");
    const before = {score: 50, total: 2, matched: 1, exact: 1, present: ["Linux"], related: [], missing: ["DNS"]};
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const approved = init?.method === "PATCH";
      const answers = init?.method === "PUT" ? {DNS: JSON.parse(String(init.body)).context} : {};
      const after = approved ? {...before, score:100, missing: [], present:["Linux","DNS"]} : before;
      const result = {...draft(approved ? "accepted" : "pending"), optimisation: {before, after, answers}};
      return new Response(JSON.stringify(url.endsWith("/studio") ? snapshot : url.endsWith("/jobs/1") ? snapshot.job : result));
    }));
    render(<App/>);
  });

  it("remembers lab context without raising the score on confirmation alone", async () => {
    fireEvent.click(await screen.findByRole("button", {name:"In a lab"}));
    expect(await screen.findByRole("button", {name:"In a lab", pressed:true})).toBeVisible();
    expect(screen.getByText("50%")).toBeVisible();
    expect(screen.getByRole("button", {name:"Forget"})).toBeVisible();
  });

  it("rescores after acceptance and compares approved text", async () => {
    fireEvent.click(await screen.findByRole("button", {name:"Accept"}));
    expect(await screen.findByText("100%")).toBeVisible();
    fireEvent.click(screen.getByRole("button", {name:"Compare"}));
    expect(screen.getByText(suggestion.original_text, {selector:"del"})).toBeVisible();
    expect(screen.getByText(suggestion.current_text, {selector:"ins"})).toBeVisible();
  });
});

it("recovers a job with no saved recommendation from the current pool", async () => {
  window.history.replaceState({}, "", "/?job=1");
  let selected = false;
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith("/recommendation") && init?.method === "POST") {
      selected = true;
      return new Response(JSON.stringify({state:"ready"}));
    }
    if (url.endsWith("/draft")) return new Response(null, {status:404});
    if (url.endsWith("/studio") && !selected) return new Response(JSON.stringify({code:"RECOMMENDATION_MISSING",message:"Missing"}), {status:409});
    return new Response(JSON.stringify(url.endsWith("/studio") ? snapshot : snapshot.job));
  }));
  render(<App/>);
  fireEvent.click(await screen.findByRole("button", {name:"Recommend a CV"}));
  expect(await screen.findByRole("button", {name:"Start tailoring"})).toBeEnabled();
});
