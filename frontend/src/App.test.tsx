import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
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

afterEach(() => vi.restoreAllMocks());

describe("job-specific tailoring studio", () => {
  it("loads separate measures and terms, then accepts a supported proposal in the preview", async () => {
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/studio")) return Promise.resolve(new Response(JSON.stringify(snapshot), { status: 200 }));
      if (url.endsWith("/draft") && (!init?.method || init.method === "GET")) return Promise.resolve(new Response(JSON.stringify(draft()), { status: 200 }));
      if (url.includes("/suggestions/") && init?.method === "PATCH") return Promise.resolve(new Response(JSON.stringify(draft("accepted")), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify({ code: "NOT_FOUND", message: "Unexpected request" }), { status: 404 }));
    }));

    render(<App />);
    expect(screen.getByText("Opening tailoring workspace")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Support Engineer" })).toBeInTheDocument();
    expect(screen.getByText("Required criteria demonstrated")).toBeInTheDocument();
    expect(screen.getByText("Skill coverage · term detection")).toBeInTheDocument();
    expect(screen.getByText("Microsoft 365")).toBeInTheDocument();
    expect(screen.getByText("Active Directory")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Suggested changes" })).toBeInTheDocument();
    expect(screen.getByText("Simplified content preview")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download tailored DOCX" })).toBeDisabled();
    expect(screen.getByText("Original")).toBeInTheDocument();
    expect(screen.getByText("Proposed")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Accept" }));
    expect(await screen.findByRole("button", { name: "Reopen" })).toBeInTheDocument();
    expect(screen.getByText(/1 accepted/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download tailored DOCX" })).toBeEnabled();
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
